# Run report: pallets/click @ 8.5.1

- base_commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- upstream checked: `08b803cf32ceb2ae6a772c62d5da42757a897d44`
- 0.25.0
- accepted 5/5 built (12 proposed); repairs used: 1
- Harbor matrix all green: True; mean mutation score: 0.793
- model cost: $2.38

| task | archetype | F2P | P2P | Harbor nop | Harbor oracle | mutation | upstream F2P pass |
|---|---|---|---|---|---|---|---|
| click-bytesize-param-type | new-parameter-type | 36 | 2434 | 0.00 | 1.00 | 0.73 | 0/36 |
| click-command-aliases | decorators-and-api | 14 | 2434 | 0.00 | 1.00 | 0.83 | 0/14 |
| click-result-assertion-helpers | testing-utilities | 11 | 2434 | 0.00 | 1.00 | 0.77 | 0/11 |
| click-option-conflicts-with | option-validation-rule | 15 | 2434 | 0.00 | 1.00 | 0.63 | 0/15 |
| click-choice-descriptions-completion | shell-completion | 13 | 2434 | 0.00 | 1.00 | 1.00 | 0/13 |
