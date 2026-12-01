"""National registers outside the US and UK, one module per country, and their --help record lists."""



# The record types each national-register command prints, shown by `mr.py <cc> --help`. national-registers.md
# says which flags are red flags and what the records lack; keep the field lists here so they match the code.
REGISTER_RECORDS = {
    "fr": """records:
  fr_company          register profile
  fr_officer          officers and the statutory auditor
  fr_finances         the register's published figures, or published: false (accounts filed
                      confidentially under art. L. 232-25, or not filed)
  fr_accounts_filed   a BODACC accounts-filing notice: financial year end, confidential or not
  fr_registered       a BODACC registration notice: registration and activity start dates
  fr_capital          a capital increase or reduction, with the capital before and after
  fr_officer_change   an officer change, in the notice's own wording
  fr_notice           every other BODACC notice, with its kind (and its description where it has one)
  fr_insolvency       an insolvency notice (none means BODACC has none)
  fr_struck_off       a striking-off notice
  fr_flag             a financial year whose accounts should have a BODACC filing notice by now and have none""",
    "ie": """records:
  ie_company          CRO profile: last and next annual return dates, the name's effective date
  ie_accounts_filed   an accounts filing, with the days it took after its annual return date
  ie_summary          notes, such as the profile's last return being newer than the yearly filings datasets
  ie_flag             an annual return overdue, or filed more than 56 days after its annual return date""",
    "lu": """records (from the newest --quarters quarterly Centrale des Bilans files):
  lu_accounts_filed   a filing: deposit date against the deadline of seven months after the year end
  lu_accounts_year    a year's main figures: total assets, equity, cash, debts, convertible loans, bank debt,
                      debts to affiliates, net result, and turnover and staff costs where the profit and loss
                      account is filed in full (abridged accounts leave turnover out)
  lu_flag             late accounts (recent: true for a year ended in the last three years), or negative equity
                      at the latest year end; quotes holds the text to quote
  lu_quarter_unreadable  a quarterly file that could not be read, so filings deposited in it are missing""",
    "no": """records:
  no_company          Enhetsregisteret profile: bankruptcy and winding-up flags, share capital, number of shares
  no_officer          a current officer or the auditor, with a person's birth month and year
  no_subunit          a sub-unit (branch or establishment), with its employees and address
  no_accounts_year    a year's filed figures (last three years), with the link to the filed PDF
  no_accounts_filed   an accounts filing: receipt date against the deadline of seven months after the year end
  no_capital          a capital change announcement
  no_agreement        a section 3-8 agreement, with the counterparty it names (usually a shareholder)
  no_notice           every other announcement, with the text of officer and auditor changes (last 24 months)
  no_flag             bankruptcy, winding-up or compulsory dissolution; negative equity at the latest year end;
                      late accounts (recent: true when the year ended in the last three years); accounts past
                      their deadline and not filed""",
    "fi": """records (PRH open data, CC BY 4.0):
  fi_company          YTJ profile: trade register status, other and former names, the Virre page
  fi_notice           a registered notice: date, type, entry codes described, topics (capital, board, auditor,
                      accounts, insolvency); deduplicated by record number
  fi_accounts_digital the period of accounts filed digitally (figures not parsed)
  fi_unavailable      a source that could not be read: the registered notices or the digital accounts
  fi_summary          dates of capital events, board and auditor changes, and accounts registrations
  fi_flag             bankruptcy, restructuring or liquidation; removal from the trade register; accounts
                      registered more than eight months after the year end, or past that deadline and not
                      registered
Without --fy-end, the year end comes from digitally filed accounts, or the deadline check is skipped.""",
    "dk": """records (every dk_* record carries transport: the source is served over plain http):
  dk_accounts_filed   a filing: approval and publication dates against the ARL section 138 deadline, its
                      documents, and a parent_group_accounts link when a parent consolidates the company
  dk_accounts_year    a year's figures, scope entity or group; reported is an IFRS report's undimensioned figures
  dk_report_facts     reporting class, audit firm, approval date
  dk_officers         executive and supervisory boards and auditors named in a report
  dk_unavailable      a year's XBRL report that could not be read
  dk_notes            notes on going concern, events after the year end, parent and related parties,
                      subsidiaries, security, and the auditor's remarks
  dk_flag             late accounts (major when more than a week late on a year ended in the last three years);
                      accounts past their deadline and not published; a gap between filed periods; negative
                      equity; a modified audit opinion; an auditor's remark on a Companies Act breach; a
                      going-concern note (severity: review)""",
    "il": """records (from the Public Knowledge Workshop's daily copy of the register):
  il_company          profile: Hebrew and English names, type, status and status_en, sub-status, registration
                      date, violating flag, last annual report year, address, objects, Israeli government
                      contracts or support, copy_date, register_url
  il_flag             a violating company (major); a status other than active (major, or minor for a voluntary
                      liquidation); a sub-status warning before strike-off; an annual report more than a year
                      behind (minor)""",
    "es": """records (from BORME section A PDFs, and section C with --scan-from):
  es_entry            a published inscription: sheet (hoja), number, date, acts, officers (each with its act and
                      role), and capital (each change with the resulting subscribed capital, nominal amounts)
  es_summary          the current capital and current officers, worked out from appointments and removals
  es_notice           a section C announcement naming the company (liquidation balance, merger, capital reduction)
  es_scan             with --scan-from: the dates, number of BORME days and province scanned
  es_unreadable       a BORME PDF that could not be read
  es_flag             dissolution, extinction, insolvency proceeding or provisionally closed sheet (major);
                      inscription numbers missing from the PDFs read (minor)""",
    "sg": """records (ACRA's open data on data.gov.sg, updated monthly):
  sg_profile          UEN, name, issuing agency, company type, status, incorporation date, address, annual
                      return date, account due date, SSIC codes, number of officers (a count), up to 15 former
                      names, data_date
  sg_sibling          with --siblings: an entity registered at the same postal code (match it by name and unit)
  sg_unavailable      a part that could not be read: the detail record or the sibling list
  sg_flag             a status other than live (major), or dissolved under a scheme by s.212(1)(d) (minor);
                      accounts past their due date (review: the data is monthly, so check Bizfile)""",
    "hk": """records (the Companies Registry's open data, updated daily; HKMA and Customs lists):
  hk_company          BRN, English and Chinese names, company type, incorporation date, registered office,
                      re-domiciliation date; status is live, since the dataset holds live local companies only
  hk_foreign_company  a registered non-Hong Kong company (by BRN): corporate name, name used in Hong Kong, place
                      of incorporation, principal place of business, registration date
  hk_svf_licence      an HKMA stored value facility licence held under the name's first distinctive word
  hk_mso_licence      a Customs money service operator licence held under that word
  hk_unavailable      a licence list that could not be read
  hk_flag             a BRN on neither the live local nor the non-Hong Kong register (major: confirm in e-Search,
                      since it may also be a business registration that is not a company)""",
    "br": """records (Receita Federal CNPJ open data via minhareceita.org; Banco Central's olinda OData; CVM):
  br_company          legal and trade name, legal form, size, head office or branch, registration status with its
                      date and reason, special situation, start date, capital in reais (capital_brl, not
                      centavos), activity, city, month of the data; chain_level when reached with --chain
  br_partner          a partner or administrator in the QSA: role, entry date, a corporate partner's head-office
                      CNPJ (partner_cnpj), a foreign partner's country and legal representative in Brazil
  br_foreign_parent   a foreign company holding a Brazilian CNPJ ("Empresa Domiciliada no Exterior"): its country
                      and city
  br_regulated        Banco Central's supervised-entity entry: entity type, authorisation status, trade name
  br_sanction         a Banco Central sanction proceeding (PAS): dates, penalty, fine in reais, status
  br_offer            a public offer registered with CVM (--offers): security, dates, amount, lead, trustee,
                      use of proceeds
  br_unavailable      a part that could not be read: Banco Central or CVM
  br_flag             a status other than ATIVA, a special situation (recuperacao judicial, falencia,
                      liquidacao), a Banco Central special regime or closure, or a Banco Central ban (major);
                      an authorisation not in activity (review)""",
    "chz": """records (the federal UID register's public web service; officers, capital and notices are not in it):
  chz_profile         UID, name, legal name, official translations, legal form code, commercial register id,
                      address, canton, UID status, commercial register status and entry status, VAT status
                      and dates, liquidation dates, the UID page and the cantonal excerpt's URL (a browser tool)
  chz_sibling         an entity whose name shares a distinctive word, with its foreign seat when it is a foreign
                      company registered for Swiss VAT (match it to the group before adding it)
  chz_unavailable     a part that could not be read: the profile, the search or the siblings
  chz_flag            deleted from the UID or commercial register, a liquidation date, or "in Liquidation" in the
                      name (major); a provisional entry or an ended VAT registration (review)""",
    "mx": """records (the SAT's open CSVs, http only; the CNBV's Padrón de Entidades Supervisadas):
  mx_sat_69b          an entry on the article 69-B list: status (Presunto, Definitivo, Desvirtuado, Sentencia
                      Favorable), the notices and publication dates, and the date the list covers
  mx_sat_69           an entry on an article 69 list (FIRMES, EXIGIBLES, NO LOCALIZADOS): first publication date
  mx_cnbv_entity      a CNBV-supervised entity sharing a word with the name: CASFIM, legal and short name, sector,
                      detail page
  mx_unavailable      a list or the register that could not be read
  mx_flag             69-B Presunto or Definitivo, or any article 69 list (major)""",
    "ind": """records (IBBI public announcements and SEBI enforcement orders, first page of each search):
  ind_ibbi_announcement  an announcement naming the company: role (debtor or applicant), type, announcement and
                      last-submission dates, debtor, applicant, insolvency professional, PDF link, remarks
  ind_sebi_order      a SEBI enforcement order whose title names the company: date, title, order page
  ind_unavailable     a search that could not be read
  ind_flag            an IBBI announcement with the company as the corporate debtor (major)""",
    "au": """records (ASIC's weekly company dataset and registers on data.gov.au; ABN Lookup):
  au_company          ACN, name, type, class and sub-class codes, ASIC status (code and meaning), registration
                      and deregistration dates, ABN, previous state of registration, the ASIC Connect link
  au_former_name      a former company name, with the date the current name started
  au_abn              ABN Lookup: entity name, ABN status, entity type, GST, main business location, ACN
  au_business_name    a business name the ABN holds, with its start date
  au_abn_history      a former entity name on the ABN, with its dates
  au_banned_org       an entry on ASIC's banned and disqualified organisations register
  au_afs_licence      an AFS licence held, with its start date
  au_credit_licence   a credit licence held: status, dates, status history
  au_unavailable      a part that could not be read: the dataset, ABN Lookup or a register
  au_flag             an ASIC status other than registered, or a banned organisation (major); ABN cancelled,
                      or the entity renamed in the last 24 months (minor); a credit licence not approved
                      (review); an ABN that does not end in the ACN (info)
No officers, documents or accounts: ASIC Connect's document list is free in a browser tool; the rest is paid.""",
    "ca": """records (Corporations Canada: the legacy JSON API and the profile page on ised-isde.canada.ca; a name
search reads the daily open-data CSVs):
  ca_profile          number (and number_formatted, GLEIF's hyphenated form), current and former names with
                      dates, status and the page's status text, act, business number, registered office,
                      director limits, type of corporation (distributing, more than 50 shareholders),
                      anniversary date, date the ISC list was last confirmed
  ca_successor        the corporation an amalgamated one became, with its number and date
  ca_activity         incorporation, amalgamation (with each amalgamating corporation's number), amendment,
                      continuance, with its date
  ca_annual_return    a filed annual return: year, annual meeting date, type of corporation
  ca_annual_filing    each year's filing status on the page (Filed, Overdue, Due to be filed), with a quote
  ca_director         a current director's name (the page gives no appointment dates)
  ca_isc              an individual with significant control: type of interest, direct or indirect, jointly,
                      the share band, start date
  ca_unavailable      a part that could not be read: the API, the profile page or an open-data file
  ca_flag             dissolved, dissolution pending, discontinued, or two consecutive annual filings overdue
                      (major); one annual filing overdue (minor); another inactive status (review)
No accounts: federal corporations file annual returns, not financial statements.""",
}

# Record types several register commands share, printed by each command that has the case.
REGISTER_COMMON_RECORDS = """also, where this command has them:
  {cc}_candidate        a company matching a name search, with its number: run again with the right one
  {cc}_note             a message: a malformed number, no such company, or something the source does not give
  {cc}_summary          counts of what was read and flagged, and what the source leaves out"""


def register_help(cc):
    """The records part of `mr.py <cc> --help`: the country's own record types, then the shared ones."""
    return REGISTER_RECORDS[cc] + "\n" + REGISTER_COMMON_RECORDS.format(cc=cc)
