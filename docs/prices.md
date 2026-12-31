# The cost estimate

The cost answers one question: what would the same tokens cost on the Claude API, at list price and in standard mode? It is not a bill, and it is not what a Claude plan costs. Screens must call it an estimate.

The prices are in `package/contents/code/burnglass/prices.json`, in US dollars per million tokens. They come from Anthropic's [pricing page](https://platform.claude.com/docs/en/about-claude/pricing), read on the table's `date`.

## The calculation

- **Cost:** each token type times its own price: input, cache read, 5-minute cache write, 1-hour cache write and output.
- **Cache savings:** the same tokens with every cache token at the input price, minus the cost. It is negative when cache writes cost more than the reads saved.
- **Day:** the price that was valid on the reply's local day. So far one price in the table changed: cache reads on Sonnet 5.5 went from $0.20 to $0.10 on [7 October 2026](https://platform.claude.com/docs/en/release-notes/overview). Sonnet 5 began with an introductory price, which then became the standard price.
- **Model:** only the exact ids in the table have a price. A new or similar name shows "no price" until somebody adds it. The `[1m]` ending, Bedrock ids (`us.anthropic.claude-…-v1:0`) and Google Cloud ids (`claude-…@20250805`) are read as the same model, at Anthropic's own API price. Short names such as `opus` have no price, because their meaning changes.

## What it leaves out

Burnglass keeps only token totals per day and model. They do not say how a request was made, so these are not in the cost:

| Left out | Effect on the estimate |
| - | - |
| Haiku 5.5 with a prompt of more than 100,000 tokens costs five times as much. The table has the lower price. | Too low, for Haiku 5.5 up to five times |
| Fast mode costs more, for example twice as much on Opus 5.5 | Too low |
| Requests over 200,000 tokens cost more in the beta of the 1M context window: Opus 4.6 until 13 March 2026, Sonnet 4 and 4.5 until 30 April 2026 | Too low |
| Web searches ($10 per 1,000) and code execution time | Too low |
| US-only processing (1.1 times the price), and the regional prices of Bedrock and Google Cloud | Too low, or different |
| The Batch API (half the price) | Too high |
| Discounts from a contract, and tax | Different |

## Older models

The pricing page no longer lists some retired models. Those have their own `source` in the table, an Anthropic page that states their price. For Sonnet 3.7, Haiku 3.5 and Mythos Preview that page has only input and output prices, and for Sonnet 3.5, Opus 3 and Haiku 3 it has no 1-hour price. The missing cache prices use the pricing page's standard multipliers: cache read 0.1, 5-minute write 1.25, 1-hour write 2.

Sonnet 3, Claude 2 and older models have no price: they were gone or going when Claude Code came out.

## How to update the table

1. Open the [pricing page](https://platform.claude.com/docs/en/about-claude/pricing). Add `.md` to its address for plain text. Compare every row, and look in the [release notes](https://platform.claude.com/docs/en/release-notes/overview) for price changes since the table's `date`.
2. **New model:** add an entry with all its ids. Never guess a price, and never copy one from a similar model. Without a source, leave the model out.
3. **Changed price:** keep the old price and add a new one after it with `"from": "YYYY-MM-DD"`, the first day of the new price. The first price of a model has no `from`.
4. Set `date` to the day on which you compared the whole page.
5. Run `scripts/check.sh`. A test compares the cache prices with the published multipliers. If a new model has other multipliers, the pricing page must say so; then add it to the test.
