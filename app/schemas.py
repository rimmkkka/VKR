#schemas.py
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class QuizQuestionCreate(BaseModel):
    question_text: str = Field(min_length=5, max_length=500)
    option_a: str = Field(min_length=1, max_length=255)
    option_b: str = Field(min_length=1, max_length=255)
    option_c: str = Field(min_length=1, max_length=255)
    option_d: str = Field(min_length=1, max_length=255)
    correct_option: str = Field(pattern="^[ABCD]$")
    order_index: int = 0


class QuizTopicCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    questions: List[QuizQuestionCreate] = Field(min_length=5, max_length=50)


class RegisterRequest(BaseModel):
    email: EmailStr
    nickname: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"