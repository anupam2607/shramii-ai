import pytest

from app.rag.retriever import answer


@pytest.mark.parametrize(
    "query,source",
    [
        ("What are your service hours?", "service-hours"),
        ("आपकी सेवा का समय क्या है?", "service-hours"),
        ("Aap kitne baje open hote ho?", "service-hours"),
        ("आपका विजिट चार्ज कितना है?", "fees"),
        ("What is the inspection fee?", "fees"),
        ("When will the technician arrive?", "arrival"),
    ],
)
def test_known(query, source):
    a = answer(query)
    assert not a["fallback"] and a["sources"][0].endswith(source)


def test_threshold():
    assert answer("What are your service hours?", threshold=1.0)["fallback"]
    for q in [
        "Do you repair rockets?",
        "What is your refund policy?",
        "Do you offer warranty discounts?",
    ]:
        assert answer(q)["fallback"]
    a = answer("How much will the repair cost?")
    assert a["fallback"] and "INR 200" in a["answer"] and "unavailable" in a["answer"]
