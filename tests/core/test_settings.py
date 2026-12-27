import pytest

from showcase.core.gemini import GeminiClient
from showcase.core.llm import Price
from showcase.core.settings import llm_from_env, llm_model, load_env_file, parse_env_text


def test_parse_env_text_handles_comments_quotes_and_export():
    text = """
# a comment
GEMINI_API_KEY=abc123
export SHOWCASE_LLM_MODEL = "gemini-2.5-flash-lite"
SINGLE='has # hash'
TRAILING=value # note
EMPTY=
not a setting
9BAD=x
"""
    assert parse_env_text(text) == {
        "GEMINI_API_KEY": "abc123",
        "SHOWCASE_LLM_MODEL": "gemini-2.5-flash-lite",
        "SINGLE": "has # hash",
        "TRAILING": "value",
        "EMPTY": "",
    }


def test_load_env_file_never_overrides_the_real_environment(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=from-file\nSHOWCASE_JOBS_DIR=elsewhere\n", encoding="utf-8-sig"
    )
    environ = {"GEMINI_API_KEY": "from-shell"}
    assert load_env_file(env_file, environ) == ["SHOWCASE_JOBS_DIR"]
    assert environ == {"GEMINI_API_KEY": "from-shell", "SHOWCASE_JOBS_DIR": "elsewhere"}


def test_missing_env_file_is_fine(tmp_path):
    environ = {}
    assert load_env_file(tmp_path / "nope", environ) == []
    assert environ == {}


def test_no_key_means_no_llm():
    assert llm_from_env({}) is None
    assert llm_from_env({"GEMINI_API_KEY": "   ", "SHOWCASE_LLM_MODEL": "x"}) is None


def test_key_gives_a_gemini_client_with_the_default_model():
    llm = llm_from_env({"GEMINI_API_KEY": "k"})
    assert isinstance(llm, GeminiClient)
    assert llm.model == "gemini-3.5-flash-lite" and llm.price == Price(0.30, 2.50)


def test_model_and_price_come_from_settings():
    llm = llm_from_env({"GEMINI_API_KEY": "k", "SHOWCASE_LLM_MODEL": "gemini-new",
                        "SHOWCASE_LLM_PRICE_IN": "0.5", "SHOWCASE_LLM_PRICE_OUT": "3"})
    assert llm.model == "gemini-new" and llm.price == Price(0.5, 3.0)
    assert llm_model({"SHOWCASE_LLM_MODEL": " "}) == "gemini-3.5-flash-lite"


def test_bad_settings_are_clear_errors():
    with pytest.raises(ValueError, match="unknown SHOWCASE_LLM_PROVIDER 'openai'"):
        llm_from_env({"SHOWCASE_LLM_PROVIDER": "openai", "GEMINI_API_KEY": "k"})
    with pytest.raises(ValueError, match="must both be numbers"):
        llm_from_env({"GEMINI_API_KEY": "k", "SHOWCASE_LLM_PRICE_IN": "cheap"})
    with pytest.raises(ValueError, match="no price known"):
        llm_from_env({"GEMINI_API_KEY": "k", "SHOWCASE_LLM_MODEL": "gemini-9-ultra"})


def test_provider_name_is_case_insensitive():
    assert isinstance(llm_from_env({"SHOWCASE_LLM_PROVIDER": "Gemini", "GEMINI_API_KEY": "k"}),
                      GeminiClient)


def test_a_comment_after_a_quoted_value_is_not_part_of_it():
    env = parse_env_text('A="abc" # note\nB=\'x y\'  # c\nD="has # inside"\nE="unclosed\n')
    assert env == {"A": "abc", "B": "x y", "D": "has # inside", "E": '"unclosed'}


def test_google_api_key_is_used_when_gemini_api_key_is_unset():
    client = llm_from_env({"GOOGLE_API_KEY": " g-key "})
    assert isinstance(client, GeminiClient)
    assert llm_from_env({"GOOGLE_API_KEY": "  "}) is None


def test_gemini_api_key_wins_over_google_api_key():
    from showcase.core.settings import llm_api_key

    assert llm_api_key({"GEMINI_API_KEY": "gem", "GOOGLE_API_KEY": "goo"}) == "gem"
