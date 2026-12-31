# The cost estimate

The cost answers one question: what would the same tokens cost on the Claude API, at list price and in standard mode? It is not a bill, and it is not what a Claude plan costs. Screens must call it an estimate.

The prices are in `package/contents/code/burnglass/prices.json`, in US dollars per million tokens. They come from Anthropic's [pricing page](https://platform.claude.com/docs/en/about-claude/pricing), read on the table's `date`.

## The calculation

- **Cost:** each token type times its own price: input, cache read, 5-minute cache write, 1-hour cache write and output.
- **Cache savings:** the same tokens with every cache token at the input price, minus the cost. It is negative when cache writes cost more than the reads saved.
- **Day:** the price that was valid on the reply's local day. So far one price in the table changed: cache reads on Sonnet 5.5 went from $0.20 to $0.10 on [7 October 2026](https://platform.claude.com/docs/en/release-notes/overview). Sonnet 5 began with an introductory price, which then became the standard price.
- **Prompt length:** a few prices are higher when the prompt of one reply is over a limit. See below.
- **Model:** only the exact ids in the table have a price. A new or similar name shows "no price" until somebody adds it. The `[1m]` ending, Bedrock ids (`us.anthropic.claude-…-v1:0`) and Google Cloud ids (`claude-…@20250805`) are read as the same model, at Anthropic's own API price. Short names such as `opus` have no price, because their meaning changes.

## Long prompts

The prompt is all input of one reply: plain input, cache reads and cache writes. When it is over the limit, every token of that reply has the higher price, output too. Exactly at the limit is still the normal price. In the table, `over` has the higher price and `prompt` the limit.

| Model | Over | When | Source |
| - | - | - | - |
| Haiku 5.5 | 100,000 | always | [pricing page](https://platform.claude.com/docs/en/about-claude/pricing#long-context-pricing) |
| Opus 4.6 | 200,000 | before 13 March 2026 | [launch post](https://www.anthropic.com/news/claude-opus-4-6), [end](https://claude.com/resources/articles/1m-context-ga) |
| Sonnet 4 | 200,000 | always | [post](https://claude.com/resources/articles/1m-context) |
| Sonnet 4.5 | 200,000 | always | the price of Sonnet 4, see below |
| Sonnet 4.6 | 200,000 | before 13 March 2026 | the price of Sonnet 4, see below |

- The logs do not say that the 1M context window was on, but the size of the prompt does: without it, these models refused more than 200,000 tokens. For Sonnet 4 and 4.5 the window ended on 30 April 2026, so no later reply can be over the limit.
- No Anthropic page still states the higher price of Sonnet 4.5 and 4.6. Their launch posts say that the price stayed the same as the model before ([4.5](https://www.anthropic.com/news/claude-sonnet-4-5), [4.6](https://www.anthropic.com/news/claude-sonnet-4-6)), the [release notes](https://platform.claude.com/docs/en/release-notes/overview) say that the higher price counted for Sonnet 4.5, and the [end of it](https://claude.com/resources/articles/1m-context-ga) names Sonnet 4.6.
- The sources give only the input and output price of a prompt over 200,000 tokens. The cache prices for it are worked out with the standard multipliers: cache read 0.1, 5-minute write 1.25, 1-hour write 2. For Haiku 5.5 the pricing page states them all.
- **Google Cloud** [publishes](https://cloud.google.com/model-garden/partner-models/pricing) the higher prices of Haiku 5.5 and Sonnet 4.5 too. Newer ids look the same there as on the Claude API.
- **Bedrock** ids get the higher price for Haiku 5.5 only, which Amazon's model card lists as "Long Context" (seen in a search result; the page itself was blocked here). Opus 4.6 had it only on Anthropic's own platform. For the Sonnet models we could not read Amazon's price list, so the table has `"bedrock": false` and the estimate can be too low.
- Imported daily totals do not know the length of a prompt. They get the normal price.

## What it leaves out

Burnglass keeps token totals per day, model and prompt length. They do not say how a request was made, so these are not in the cost:

| Left out | Effect on the estimate |
| - | - |
| Fast mode costs more, for example twice as much on Opus 5.5 | Too low |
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
   A price for longer prompts goes in `over`. A limit that is not in `PROMPT_BANDS` in `contract.py` must be added there, and it only works for replies that are read after that.
4. Set `date` to the day on which you compared the whole page.
5. Type the input and output prices from the page into `test_published_prices` too. Do not copy them from the table: the test is there to catch a slip.
6. Run `scripts/check.sh`. A test compares the cache prices with the published multipliers. If a new model has other multipliers, the pricing page must say so; then add it to the test.
