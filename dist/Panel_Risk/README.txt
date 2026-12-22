BUNDLE: Panel_Risk
PRODUCT KIND: Auxiliary utility
LIST PRICE: 49 USD
VERSION: 1.02
MT5 BUILD: 6259
CATEGORY: Market > MetaTrader 5 > Utilities > Risk management

WHAT THIS BUNDLE IS

The upload kit for the Panel_Risk product listing. It holds the product file, the
asset the listing uses, the paste-ready submission text, the changelog and the version
record. listing.txt is one labelled block per marketplace form field. Nothing here needs
editing before upload.

FILES

listing.txt      one labelled block per form field: name, short description, full description,
                 category, tags, screenshots, price, what it does not claim, upload order
SUBMISSION_PAYLOAD.txt
                 paste-only field blocks for the product form, in form order, plus
                 the screenshot check table and the still-pending items
changelog.md     the version record of this build
version.txt      the version number of the product file
README.txt       this file
PRODUCT FILE

Panel_Risk.ex5   the compiled product file. It is the only file uploaded as the
                 product.

screenshots/     screenshot_1.png (1280x720, CANDIDATE ONLY - NOT compliant with SLOT 1:
                 no "Unrealised P/L: LOSS" row; do not upload - see
                 MODERATION_PREFLIGHT.md sec.6), plus the programme's demo renders (a
                 withheld bot's recorded trade - must not be uploaded). A compliant
                 capture with a live losing position is still required; see [SCREENSHOTS].


WHY THERE IS NO .mq5 SOURCE IN THIS BUNDLE

The marketplace accepts only a compiled EX5 file. Rule IV.1 of the Rules of Using the Market
Service: the Product offered through the Market service can be provided only as a compiled
file with the EX5/EX4 extension. No marketplace category requires source. Source is therefore
not included, and adding it would not make the bundle more uploadable.

WHAT THIS PRODUCT DOES NOT CLAIM

- It makes no performance claim of any kind. No return, no profit factor, no win rate as a
  claim, no drawdown improvement, no edge.
- It is not a signal, not a trading Expert Advisor and not a strategy. It does not predict price.
- It is read-only: it places no order. It has no order path.
- No moderation pass is claimed. Only the marketplace operator can pass moderation. This
  bundle is a self-check, not a pass.
- No revenue, customer, retention, cost-of-acquisition or unit-economics figure is claimed.
  There are none to claim.
- No latency figure is claimed. None was measured.
- No comparison against another seller's product is claimed. We have not run their code.

THE PRODUCT IS READ-ONLY

It places no trade. There is no order path in it: no OrderSend, no PositionOpen, no
TRADE_ACTION_DEAL, no CTrade. It sizes nothing on the account and holds no risk budget.
That is the product, not a limitation.
