# Iceland

Part of [national-registers.md](../national-registers.md): follow its general instructions and checks; this file gives Iceland's registers. Checked with an Icelandic main target (Controlant, December 2026).

## Profile, officers and owners

Skatturinn's company register (Fyrirtækjaskrá), in a browser tool only: `https://www.skatturinn.is/fyrirtaekjaskra/leit/kennitala/<kennitala>` (the 10-digit identification number). Its robots.txt has `Disallow: /fyrirtaekjaskra/leit`, which bars the kennitala pages and the name search (`/fyrirtaekjaskra/leit?nafn=<name>`, which redirects to the kennitala page when it finds one company) as well. The free page shows:
- name, address, legal form (ehf. is a private limited company, hf. a public one), founding date, activity code, and VAT number;
- the board and chair ("Forráðamaður") only;
- beneficial owners with birth year and month, share and type ("Óbein stjórnun" is indirect control; "Stjórn skráð sem eigandi" means no person holds more than 25%, so the board is listed);
- the register-document list, and the accounts list with each year's filing date. Former names, including shelf names such as "BBL 202 ehf.", may appear only in the accounts list.

The full officer list (managers, procuration holders) is in the free overview ("Gjaldfrjálst yfirlit"), but it goes through the register's cart, whose checkout asks for personal data: do not check out. Record the managers under Gaps unless another source names them.

## Accounts

The accounts themselves also sit behind the cart, so first look for audited accounts on the company's governance or investor page (Controlant publishes its own). Each filed set includes a list of all shareholders with their holdings at the year end, so the company's own copy may carry it too.

Skatturinn's filing page (`https://www.skatturinn.is/fyrirtaekjaskra/arsreikningaskra/skil-a-arsreikningum/`, which scripts may fetch) gives the deadlines under Act 3/2006: accounts are filed no later than one month after the general meeting approves them, and the meeting and the filing must both be within eight months of the year end (31 August for a December year end). A company reporting under IFRS holds its general meeting within four months of the year end and files straight after it. Compare the accounts list's filing dates with these: a late year in the last three years is a red flag ranked low, as the brief says.

## Insolvency and notices

Lögbirtingablaðið, the official gazette, publishes bankruptcy and liquidation notices. Its notice search needs a subscription login (its robots.txt redirects to the sign-up page), and the free issue PDFs (`https://files.logbirtingablad.is/adverts/issues/<year>/lbl-<n>-<year>.pdf`) are listed by issue only. Search the web limited to logbirtingablad.is, and record the gazette search under Gaps.

## Courts and regulators

- Courts: `https://island.is/domar?q=<name>`, in a browser tool, searches the district courts, Landsréttur, Hæstiréttur and Endurupptökudómur together (domstolar.is, landsrettur.is and haestirettur.is redirect there; fetch tools get 403). Quote a hyphenated name: "C-Loggers" unquoted returned 4,574 hits.
- Seðlabanki Íslands (financial supervision, FME): `https://www.sedlabanki.is`, for supervised firms only; its robots.txt allows most paths.
- Nasdaq CSD Iceland's issuer list (`https://www.nasdaqcsd.com/statistics/iceland/en/issuers/`) lists companies with registered securities, with kennitala and LEI; its robots.txt bars query URLs, so use a browser tool.

No `mr.py` command covers Iceland: the register is barred to scripts, Skatturinn's web services are for software vendors, and island.is's X-Road services need membership.
