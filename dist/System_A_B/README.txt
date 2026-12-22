BUNDLE: System_A_B
PRODUCT KIND: Library for expanding program functionality during development
LIST PRICE: 39 USD
VERSION: 1.00
MT5 BUILD: 6259
CATEGORY: Market > MetaTrader 5 > Libraries

WHAT THIS BUNDLE IS

The upload kit for the System_A_B product listing. It holds the product file, the
asset the listing uses, the paste-ready submission text, the changelog and the version
record. listing.txt is one labelled block per marketplace form field. Nothing here needs
editing before upload.

FILES

listing.txt      one labelled block per form field: name, short description, full description,
                 category, tags, screenshots, price, what it does not claim, upload order
changelog.md     the version record of this build
version.txt      the version number of the product file
README.txt       this file
PRODUCT PAYLOAD

src/mql5bots/system/chassis.py      the governance chassis (Python)
src/mql5bots/system/console.py      the operator console (Python)
tools/verification_report.py        the verification report (Python)
mql5/include/RiskGovernance.mqh     the MQL5 include header shape of the chassis
mql5/panel/RiskGovernancePanel.mq5  the MQL5 panel shape of the chassis
Panel_Core.ex5                      the console's shared panel shell, bundled here and not
                                    sold separately
Panel_Journal.ex5, Panel_News.ex5, Panel_Risk.ex5
                                    the console's three panel tabs

There is NO compiled EX5 or EX4 for the chassis, the console or the verification report.

screenshots/                        the programme's demo renders (copied from docs/demo/),
                                    with a note stating what they are and what they are NOT.
                                    They are not a capture of this product: they show a
                                    withheld bot's recorded trade, so they must not be
                                    uploaded. A compliant capture is a human step.

THE DELIVERY SHAPE, AND MARKETPLACE ADMISSION - READ BEFORE UPLOAD

This product is a developer tool. Its payload is:

  src/mql5bots/system/chassis.py      the governance chassis (Python)
  src/mql5bots/system/console.py      the operator console (Python)
  tools/verification_report.py        the verification report (Python)
  mql5/include/RiskGovernance.mqh     the MQL5 include header shape of the chassis
  mql5/panel/RiskGovernancePanel.mq5  the MQL5 panel shape of the chassis
  Panel_Core.ex5                      the console's shared panel shell, bundled here and not sold
                                      separately
  Panel_Journal.ex5                   the console's journal tab
  Panel_News.ex5                      the console's news tab
  Panel_Risk.ex5                      the console's risk tab

Rules of Using the Market Service, section I.1: the Market section of mql5.com is a service for safe
purchasing and selling of programs written in the MQL5/MQL4 language. Section IV.1: the Product
offered through the Market service can be provided only as a compiled file with the EX5/EX4
extension. The chassis, the console and the verification report are Python, and no compiled EX5 or
EX4 exists for them. The MQL5 panel shape in this bundle has never been compiled: no compiler and no
run have touched it.

Therefore this bundle as assembled CANNOT be uploaded to the MQL5 Market service as a product. It
needs either a different distribution channel for the Python tool, or an MQL5 wrapper that is
compiled to EX5 first. That compile is a human step and is not faked here.

PANEL_CORE IS BUNDLED, NOT SOLD SEPARATELY

Panel_Core is the shared panel shell. The launch plan states it is plumbing and is not a product
alone, and the console document states the console integrates Panel_Core with Panel_Journal,
Panel_News and Panel_Risk. It is therefore bundled into this System A and System B bundle and has no
bundle of its own.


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
