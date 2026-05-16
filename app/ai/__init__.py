"""
AI module — Geração de conteúdo com IA.

Atualmente: Templates heurísticos.
Preparado para: OpenAI API, GPT-4, etc.

Usage:
    from app.ai import get_copy_generator
    
    gen = get_copy_generator()
    copy = gen.generate(offer)
"""

from app.ai.copy_generator import CopyGenerator, get_copy_generator

__all__ = ["CopyGenerator", "get_copy_generator"]
