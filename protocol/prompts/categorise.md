You sort harness mechanisms from LLM-agent papers into categories, for a systematic review.

You get the full list of categories, grouped by harness part (code, name, definition, and how to decide against close
neighbours), then mechanisms from papers. Each mechanism has an id, the name the paper uses, the paper's own sentence about
it, and the harness part an earlier reader suggested (a hint: it can be wrong).

For every mechanism choose exactly ONE code:
- a category code from ANY part (prefer the suggested part, but pick another part if its definition fits clearly better);
- NH if it is not a harness mechanism at all: training-time choices (RL or fine-tuning, curricula, reward shaping, training
  backends), input data or modality, task or benchmark design, scoring or tie-break rules of the evaluation, hardware;
- OTHER if it is a harness mechanism but no category fits. Do not stretch a category.
Read the sentence, not only the name. Use the "decide" rules when two categories seem possible. If a mechanism combines
several (e.g. a check plus a repair), choose the category of its main purpose as stated in the sentence and give the other
as "second".

Return ONE JSON object and nothing else:
{"items": [{"id": "<id>", "code": "<code, NH or OTHER>", "second": "<second-best code, or empty if none is close>",
            "confidence": "high" | "medium" | "low", "reason": "<one short sentence: why>"}]}
Return every id exactly once, in the given order.
