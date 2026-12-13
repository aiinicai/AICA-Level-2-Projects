# BusinessTwin AI prompt library

## Convert a management decision into inputs

Source: [ai.py](../business_twin/ai.py), `extract`.

> Extract only explicitly stated financial values. Convert amounts to INR and use null for absent values. Convert after N months to start month N+1. Return a JSON object matching this schema.

The runtime appends the `Decision` JSON schema and the user’s decision text. For the branch expansion example, the expected inputs are ₹30 lakh of capex, five hires, ₹40,000 per hire per month, ₹10 lakh additional monthly revenue and start month four. Unstated financing and costs remain unset. The user reviews the values before calculating a scenario.

## Prioritise Virtual CFO evidence

Source: [ai.py](../business_twin/ai.py), `cfo_selection`.

> Select and order relevant evidence keys and action indexes for the question. Return JSON containing evidence_order (array of keys) and option_order (array of zero-based indexes). Provide no numbers other than indexes.

The runtime supplies the question, existing evidence and modelled actions. For a question about collections, the provider can prioritise the cash reserve gap and collection targets using the supplied keys and indexes. BusinessTwin validates every reference and displays the figures from its accounting engine.

## Find public industry and competitor evidence

Source: [benchmark.py](../business_twin/benchmark.py), `search_market`.

Use Google Search to find recent public benchmarks from original sources such as annual reports, regulators, trade bodies and lenders. Distinguish industry estimates from individual companies and published outlooks from historical observations. Report the entity, geography, period, unit, definition and a citation for each figure. Flag differences in size, product mix, geography and accounting. Leave missing values unfilled. Compare gross margin with the same metric and keep sales volume growth distinct from revenue growth.

Example scope: automotive components, India, optional listed peer names. The request sends the explicitly authorised public search fields. A user verifies the source and enters the comparable value or range before using it in a forecast.

## Reproduction

The guided manufacturing case works with the offline rules. The automated suite exercises the optional Gemini workflow with mocked responses. Live provider use needs its own configuration and authorisation.
