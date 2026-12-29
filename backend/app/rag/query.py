import re


def preprocess_query(question: str) -> str:
    question = question.strip()
    question = re.sub(r"\s+", " ", question)
    question = re.sub(r"<script\b[^>]*>.*?</script>", "", question, flags=re.I)
    return question
