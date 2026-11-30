from src.testEngine.schemas import Direction, TestShcema, TestQuestionShcema, TestAnswerSchema
from src.testEngine.models import Question, Attempt, AttemptQuestion

import math
import uuid
import random
from abc import ABC, abstractmethod
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func


class WrongClassError(Exception):
    def __init__(self, *args: object, is_first, meassage="Выбран не верный конструктор теста") -> None:
        self.is_first = is_first
        self.message = self.message
        super().__init__(*args, self.message)

    def __str__(self) -> str:
        return f"{self.is_first} -> {self.message}"

class QuestionListEmptyError(Exception):
    def __str__(self) -> str:
        return "Question list empty"


class BaseTest(ABC):
    """Общая логика подбора вопросов. Наследники задают только difficulty_weights()."""

    LEVELS = 3
    SIGMA = 0.7
    NUMBER_OF_QUESTIONS = 20
    TARGET_WEIGHT = 0.2   # вклад целевого уровня в центр теста
    SELF_WEIGHT = 0.8     # вклад второго параметра (самооценка или прошлый результат)
    LEVEL_WEIGHT = 0.7
    TARGET_WEIGHT_2 = 0.3

    def __init__(
        self,
        session: AsyncSession,
        user_id: uuid.UUID | None,
        direction: str,
        skill: str,
        target: int,
    ) -> None:
        self.session = session
        self.user_id = user_id
        self.direction = Direction(direction).value  # ValueError, если направления нет в Enum
        self.skill = skill
        self.target = target

    # ---------- то, что различается у типов тестов ----------

    @abstractmethod
    async def difficulty_weights(self) -> dict[int, float]:
        """Доля вопросов для каждой сложности (сумма долей равна 1)."""

    # ---------- общая логика ----------

    async def _weights_from_mix(self, mix: float) -> dict[int, float]:
        """mix (0..100) -> центр на шкале сложности -> колокол весов."""
        mix = min(max(mix, 0), 100)
        center = 1 + (mix / 100) * (self.LEVELS - 1)
        raw = {
            d: math.exp(-((d - center) ** 2) / (2 * self.SIGMA**2))
            for d in range(1, self.LEVELS + 1)
        }
        total = sum(raw.values())
        return {d: w / total for d, w in raw.items()}

    @staticmethod
    async def to_quotas(weights: dict[int, float], total: int) -> dict[int, int]:
        """Доли -> целые количества вопросов, сумма равна ровно total."""
        raw = {d: w * total for d, w in weights.items()}
        quotas = {d: int(v) for d, v in raw.items()}
        left = total - sum(quotas.values())
        by_remainder = sorted(raw, key=lambda d: raw[d] - quotas[d], reverse=True)
        for d in by_remainder[:left]:
            quotas[d] += 1
        return quotas

    async def get_seen_question_ids(self) -> set[uuid.UUID]:
        if self.user_id is None:
            return set()
        stmt = (
            select(AttemptQuestion.question_id)
            .join(Attempt, Attempt.attempt_id == AttemptQuestion.attempt_id)
            .where(
                Attempt.user_id == self.user_id,
                AttemptQuestion.question_id.is_not(None),
            )
            .distinct()
        )
        res = await self.session.execute(stmt)
        return {qid for qid in res.scalars() if qid is not None}

    async def _fetch(
        self, difficulty: int, limit: int, exclude_ids: set[uuid.UUID]
    ) -> list[Question]:
        """До `limit` случайных вопросов одной сложности, кроме exclude_ids."""
        if limit <= 0:
            return []
        stmt = (
            select(Question)
            .where(
                Question.direction == self.direction,
                Question.skill == self.skill,
                Question.difficulty == difficulty,
            )
            .options(selectinload(Question.answers))
        )
        if exclude_ids:
            stmt = stmt.where(Question.question_id.not_in(list(exclude_ids)))
        stmt = stmt.order_by(func.random()).limit(limit)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def pick_questions(
        self, quotas: dict[int, int], seen_ids: set[uuid.UUID]
    ) -> list[TestQuestionShcema]:
        total = sum(quotas.values())
        chosen: list[TestQuestionShcema] = []
        chosen_ids: set[uuid.UUID] = set()

        async def take(difficulty: int, limit: int, exclude: set[uuid.UUID]) -> None:
            for question_raw in await self._fetch(difficulty, limit, exclude | chosen_ids):
                answer_list = [TestAnswerSchema(answer_text=answer.answer_text, answer_id=answer.answer_id) for answer in question_raw.answers]
                chosen.append(TestQuestionShcema(
                    question_text=question_raw.question_text,
                    answer_list=answer_list,
                    question_id=question_raw.question_id,
                    difficulty=question_raw.difficulty,
                    direction=question_raw.direction,
                    skill=question_raw.skill,
                    ability=question_raw.ability
                ))
                chosen_ids.add(question_raw.question_id)

        # Этап 1: по квотам, только новые вопросы
        for difficulty, n in quotas.items():
            await take(difficulty, n, seen_ids)

        # Порядок добора: сначала сложности, ближайшие к центру теста
        center = sum(d * n for d, n in quotas.items()) / total if total else 0
        by_distance = sorted(quotas, key=lambda d: abs(d - center))

        # Этап 2: добор недостающего, всё ещё только новые
        for difficulty in by_distance:
            await take(difficulty, total - len(chosen), seen_ids)

        # Этап 3: если не хватило, разрешаем повторы
        for difficulty in by_distance:
            await take(difficulty, total - len(chosen), set())

        random.shuffle(chosen)
        return chosen

    async def build(self) -> list[TestQuestionShcema]:
        quotas = await self.to_quotas(await self.difficulty_weights(), self.NUMBER_OF_QUESTIONS)
        x = await self.pick_questions(quotas, await self.get_seen_question_ids())
        return x


class FirstTest(BaseTest):
    """Первый тест: центр сложности зависит от цели и самооценки."""

    def __init__(
        self,
        session: AsyncSession,
        user_id: uuid.UUID | None,
        direction: str,
        skill: str,
        target: int,
        self_rating: int,
    ) -> None:
        super().__init__(session, user_id, direction, skill, target)
        self.self_rating = self_rating

    async def difficulty_weights(self) -> dict[int, float]:
        mix = self.TARGET_WEIGHT * self.target + self.SELF_WEIGHT * self.self_rating
        return await self._weights_from_mix(mix)

class RepeatTest(BaseTest):
    def __init__(self, session, user_id, direction, skill, target, level: float):
        super().__init__(session, user_id, direction, skill, target)
        self.level = level

    async def difficulty_weights(self) -> dict[int, float]:
        mix = self.TARGET_WEIGHT_2 * self.target + self.LEVEL_WEIGHT * self.level
        return await self._weights_from_mix(mix)


        
