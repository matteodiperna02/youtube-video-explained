# Recorded OpenAI responses

Bodies of `POST /v1/responses` in the wire format of the OpenAI Responses API, replayed by
`tests/test_openai_integration.py` through the real `openai` SDK (an `httpx.MockTransport`
answers instead of the network).

- `summary_uyadgbs4AQY.json`: the structured answer (`Summary`) of `gpt-5.4-mini` for the
  video `uyadgbs4AQY` (*Teoria patente B | Lezione#1*, English summary, prompt `v2`), with
  its real token counts (3,167 input, 999 output). The text is the model's real output, as
  saved in the report of the development database on 2026-12-17; the envelope (ids,
  timestamps, reasoning tokens) was rebuilt in the API format, since that analysis was not
  captured at the HTTP level.

To refresh it after a change of prompt or model, run one real analysis (it costs about
$0.007), take the response text from the log (`uv run python main.py logs show <RUN> --full`)
and put it in `output[1].content[0].text`, with the `usage` of the call.
