"""Regression: GET /settings/{id} must return the saved values.

A validation block for the POST-only `spelling_prefs` param was once pasted
into the GET handler, so every read 500'd (NameError) and the apps silently
fell back to defaults - e.g. Chinese word cards' daily word count reset to 10.
"""
import pytest
from fastapi import HTTPException
from sqlmodel import SQLModel, Session, create_engine

from src.routes.settings import get_settings, update_settings


def _session():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_saved_num_study_words_is_read_back():
    with _session() as session:
        update_settings(1, num_study_words=30, session=session)
        assert get_settings(1, session=session).num_study_words == 30


def test_spelling_prefs_still_validated_on_post():
    with _session() as session:
        with pytest.raises(HTTPException):
            update_settings(1, spelling_prefs="[1]", session=session)
        update_settings(1, spelling_prefs='{"a": 1}', session=session)
