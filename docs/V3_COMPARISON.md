# Twelve matched writing samples

This is a small diagnostic. One error moves a rate by 16.7 percentage points. The six public-domain book samples and six new ChatGPT passages are not representative of current student work. The books are historical and may have been seen in pretraining. There are no assisted examples in this comparison.

The [public prediction endpoint](https://huggingface.co/spaces/aaappp7878/ai-text-detector) returned two individual classifier labels. We use Human versus ChatGPT for [Hello-SimpleAI](https://huggingface.co/Hello-SimpleAI/chatgpt-detector-roberta) and Real versus Fake for [OpenAI RoBERTa](https://huggingface.co/openai-community/roberta-base-openai-detector), which was designed for GPT-2. We discarded the host’s composite score because its code does not count the Fake label as AI. See [individual labels, hashes and local scores](../eval/results/v3-comparison.json).

No private drafts were uploaded. [Pangram section 10](https://www.pangram.com/terms-of-service) restricts third-party agents. [ZeroGPT sections 9 and 10](https://www.zerogpt.com/terms-of-use) restrict automated access and competitive benchmarking. Neither service was used.

All twelve inputs meet the length and language requirement. Exact counts the six generated samples assigned the generated label. External services are binary. Local values use FP32 and the same Strict rule as the browser.

| Detector | Eligible human FPR | Overall human FPR | Abstain | Any AI recall | Exact generated |
|---|---:|---:|---:|---:|---:|
| Hello-SimpleAI | 1/6 | 1/6 | 0/12 | 3/6 | 3/6 |
| OpenAI RoBERTa | 1/6 | 1/6 | 0/12 | 0/6 | 0/6 |
| 3A Strict | 0/6 | 0/6 | 0/12 | 6/6 | 2/6 |
| 3B Strict | 0/6 | 0/6 | 0/12 | 6/6 | 2/6 |
| 3C Strict | 1/6 | 1/6 | 0/12 | 5/6 | 2/6 |

## Per-input verdicts

| ID | Source | Hello-SimpleAI | OpenAI RoBERTa | 3A | 3B | 3C |
|---|---|---|---|---|---|---|
| D1 | Chapman | Human | Human | Human | Human | Light |
| A1 | New ChatGPT sample | Human | Human | Light | Light | Human |
| D2 | Lewis Carroll | Generated | Human | Human | Human | Human |
| A2 | New ChatGPT sample | Generated | Human | Generated | Generated | Generated |
| D3 | Jane Austen | Human | Human | Human | Human | Human |
| A3 | New ChatGPT sample | Generated | Human | Light | Light | Light |
| D4 | Arthur Conan Doyle | Human | Human | Human | Human | Human |
| A4 | New ChatGPT sample | Human | Human | Light | Light | Light |
| D5 | Herman Melville | Human | Generated | Human | Human | Human |
| A5 | New ChatGPT sample | Generated | Human | Generated | Generated | Generated |
| D6 | Mary Wollstonecraft Shelley | Human | Human | Human | Human | Human |
| A6 | New ChatGPT sample | Human | Human | Light | Light | Moderate |
