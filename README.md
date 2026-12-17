# SnoPUD - HomeAssistant integration

![Home Assistant Energy dashboard showing daily SnoPUD electricity usage and total cost](docs/images/energy-dashboard.png)

Import total energy usage and cost of your home in Snohomish County, WA from the Snohomish Power Utility District (SnoPUD) website (https://snopud.com).

## Use of AI

I used Codex to make this entire project except for this readme. I have *not* reviewed the source code directly. Everything was written by Codex except for this readme.

## Status

Work in process.

## Prerequisites

1. SnoPUD must have already upgraded your meter as part of their [ConnectUp program](https://www.snopud.com/community-environment/our-energy-future/projects/connect-up/). If you are able to run reports with 15-minute interval granularity, your meter has already been upgraded.

2. A SnoPUD user account with access to retrieve usage data and financial (billing) info. Do not use your primary SnoPUD account since it has access to make payments or modify account info and this integration stores the credentials you provide to retrieve usage data. Instead, it's recommended that you create a new email address for this integration and add it as a secondary user to your SnoPUD account.
