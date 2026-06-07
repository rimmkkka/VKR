#__init__.py

from .quiz import QuizGame
from .storytelling import StoryTellingGame
from .mafia import MafiaGame
from .crocodile import CrocodileGame


registry = {
    "quiz": QuizGame,
    "storytelling": StoryTellingGame,
    "mafia": MafiaGame,
    "crocodile": CrocodileGame,
}