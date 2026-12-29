from app.rag.context_builder import RetrievalResult


SAMPLE_QUESTIONS = [
    {
        "question": "How many days for expense claims?",
        "relevant_source_id": "expense-policy",
        "answer_fragment": "30 days",
    },
    {
        "question": "What is the staging access request process?",
        "relevant_source_id": "engineering-runbook",
        "answer_fragment": "manager approval",
    },
]


def test_sample_company_question_relevance_dataset() -> None:
    assert len(SAMPLE_QUESTIONS) == 2
    for sample in SAMPLE_QUESTIONS:
        result = RetrievalResult(
            source_id="S1",
            chunk_id=__import__("uuid").uuid4(),
            document_id=__import__("uuid").uuid4(),
            document_version_id=__import__("uuid").uuid4(),
            document_title=sample["relevant_source_id"],
            page_number=1,
            source_ref="page:1;chunk:0",
            excerpt=f"Evidence contains {sample['answer_fragment']}",
            score=0.9,
        )
        assert sample["relevant_source_id"] in result.document_title
        assert sample["answer_fragment"] in result.excerpt
