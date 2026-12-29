# Retrieval acceptance checks

The handbook consists of seven FAQ sections and one pricing section. A sentence transformer encodes each passage including its multilingual query aliases. The model uses 384 dimensions. Normalization makes the FAISS inner product a cosine score. A source must appear in the top three, clear 0.81 and contain a matching topic alias. The language model, if enabled, selects among existing passages. It cannot return an unsourced paragraph.

Observed local scores from `python -m app.rag.retriever` with intfloat/multilingual-e5-small. Scores are rounded and can vary slightly across CPU builds.

| Question | Leading passage | Score | Decision |
|---|---|---:|---|
| What are your service hours? | Service hours | 0.88487 | Answer |
| आपकी सेवा का समय क्या है? | Service hours | 0.88103 | Answer |
| Aap kitne baje open hote ho? | Service hours | 0.83523 | Answer |
| आपका विजिट चार्ज कितना है? | Visit and inspection fees | 0.81938 | Answer |
| Do you repair rockets? | Appliance coverage | 0.82430 | Unavailable |
| What is your refund policy? | Warranty | 0.84241 | Unavailable |
| How much will the repair cost? | Visit and inspection fees | 0.87367 | Explain the fee, escalate the final quote |

The initial cutoff of 0.82 excluded the Hindi fee question. A cutoff of 0.81 recovers it. Refunds and rockets score higher, so similarity alone would be unsafe. Tests force a threshold of 1.0 and verify rejection, then check English, Hindi, Hinglish, unsupported queries and the price exception at the configured cutoff. These are acceptance probes on authored examples, not an accuracy benchmark. Production evaluation needs unseen questions, false-answer analysis and periodic recalibration. Restart the API when the Markdown changes because the index is built lazily and cached in process.
