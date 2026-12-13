# Changelog

All notable changes to this project are documented here. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Added
- `sosia map clean --session NAME [--dry-run]` (`sosia mappa pulisci --sessione NOME [--prova]`) removes from the map of
  a session the entries that are not personal data: Italian or legal dictionary words (also plural or upper case),
  protected words, pieces of less than 3 letters and pure numbers. Surnames that are also words («Rossi», «Ferro»,
  «Conte») stay if they were seen next to a first name or after a title. `--dry-run` prints only how many entries would
  go, by category. Without it, an encrypted copy of the previous map is saved next to the session (and deleted with it).
- `sosia redo --session NAME FOLDER` (`sosia rifai`) rewrites the fake texts already produced, without reading the
  documents again: each file goes back to the real values in memory only (previous map), is pseudonymised again with the
  clean map and the current rules, and is replaced atomically. The real text is never written to disk; files already
  redone are skipped, so an interrupted run can be started again. Only numbers are printed.
- `sosia verify` also counts dictionary words replaced, protected names with more than one fake name and people with
  more than one fake name for variants of the same writing (numbers only).
- `sosia verify` also counts the file numbers changed: a case, judgment, invoice or protocol number in the output that
  is the fake value of a number in the map.

### Changed
- File numbers are never changed, also without `atti_pubblici`: numbers after a case or document label (RG, R.G.,
  R.N.G., RGNR, ruolo, sentenza, decreto, ordinanza, fattura, protocollo, delibera, determina, repertorio, ...), after
  «n.», «N.», «nr.», «numero», and every number in the form number/year («4003/2016», «2018/197348»), also as OCR
  reads them («RG n, 4003», «r. 449/2019», «4OO3/2016», «33 10/2014»). The same number keeps the same fate in the whole
  document: next to «4003/2016» a bare «4003» stays too. Personal codes recognised with confidence (codice fiscale,
  IBAN, phone, health card, ID documents, bank account after «c/c») still change, and so do street numbers, dates of
  birth («n. 18 dicembre 1982») and month/year dates («competenza 07/2025»).

### Fixed
- Years, amounts and register numbers never change with `date="nascita"`, also when OCR glues them to a word: a common
  word followed by a year, a year range or a number with the year («anno2003», «nel2003», «Bilancio2003»,
  «marzo2003», «anni2003-2004», «Dichiarazione730/2003», «prot2003/45») is no longer a code with a fake value. Names
  followed by a year («rossi1985») still change. With `atti_pubblici=True` the numbers after «registro», «Registro
  generale», «Reg. gen.» stay as they are, like those of «R.G.». Amounts with a leading zero («057.265,04») were
  already left unchanged and are now covered by tests.
- A word that is not in the lists of first names and surnames and is one letter (two on long words) away from an
  Italian or legal word is OCR noise, not a surname («Mario Ricorrcnte», «Anna Sentenxa»): only the first name
  changes. A word just as close to a known surname («Rossl», «Esposlto») still counts as a surname, and surnames of
  the lists that look like words («Rossi», «Ferro», «Conte») are unchanged. «Gentile» after a first name («Luca
  Gentile») and «Gentile Luca» after another word on the same line («Presente Gentile Luca,») are the surname; before,
  the real surname stayed. «Gentile Luca,» at the start of a letter is still the greeting.
- A known surname with the initial attached («M.Rossi», «M.ROSSI», «M.Rossi.pdf») gets the same fake name as «M.
  Rossi» («F.Ferrandi»). Before, only the initial became fake, the real surname stayed in clear and the piece ended in a
  placeholder. A known surname with its last letter split by OCR («Ross i Mario», «ROSS I MARIO») gets the same fake
  surname with the same split («Ferrand i Fausto»); before, «Ross» became a new first name and the «i» stayed.
  Variants that differ only by an accent («Niccolò» and «Niccolo», «Bertè» and «BERTE'») still go to a placeholder: the
  map key has no accents, and one fake name could not give each variant back its own accent.
- Public bodies and `intoccabili` names misread by OCR are recognised and left as they are: 1/l/I and 0/O swapped,
  «rn» for «m», single spaces inside a word and, on long words only, one or two different letters («Tribunaie di Roma»,
  «Tribunalc di Roma», «Corte d'Appel1o di Roma», «Azienda Sanitarla Locale Roma 2», «Cornune di Roma», «Vi1la dei
  Fiori», «VILLA DEI FI0RI», «Villa dei Fio ri»). Before, with `atti_pubblici=True` the town of the body was changed,
  and the pieces of a protected name that are also known surnames became fake surnames («Zucche1li dei Fiori»). The
  tolerance applies only inside the name of a body or of a protected name, never to surnames.
- The local part of a fake e-mail written by the model with another domain («fausto.ferrandi@libero.it»,
  «fausto.ferrandi at gmail.com») is restored whole. Before, only the first name came back and the result was half real
  and half fake. A fake postal code alone is restored after the word «CAP»; without it, it is reported in `incerti`.
- Long texts in a single line (text taken from a PDF without line breaks) are no longer slow. Before, every date and
  every upper case name read the whole line again, and 200 KB took about 30 seconds instead of 6.
- Court names split by OCR («TRIBUN ALE DI SALERNO», «Tribu nale di Salerno», «Corte d'Ap pello di Napoli») are read
  as courts. Before, with `atti_pubblici=True` the town of the court was changed.
- Upper case lines of bank statements («ESTRATTO CONTO AL 31 DICEMBRE 2024 SALDO CONTABILE», «IT 2024 DICHIARAZIONE
  ANNUALE») are no longer read as an IBAN. An IBAN with a wrong check digit and a whole word inside is not an IBAN.
- European case law identifiers («ECLI:IT:CASS:2021:12345CIV») stay as they are. Before, the end of the code became a
  postal code with a town or a fake code.
- «Riga» followed by a number («Riga 12 del quadro RW») is no longer the capital of Latvia. «a Riga», «nato a Riga» are
  still the town.
- Two common words next to each other in lower case («il vino rosa costa poco») no longer take the fake of a known
  person («Rosa Costa»). «mare», «vino», «neve» and a few other words that are also surnames stay words in lower case.
- A first name followed by a Roman numeral («Università Federico II», «Papa Giovanni Paolo II», «Carlo III») is no
  longer a person. After a surname («Marco Bellini III») the person is replaced and the numeral stays.
- A place word before a first name («Teatro Massimo», «Ponte Vittorio», «Aeroporto Leonardo», «Stadio Diego», «Costa
  Azzurra») is no longer read as «Surname Name». Common surnames before a name («Costa Mario», «Villa Marco») are still
  replaced.
- A surname that is also a town («Ferrara», «Messina») is replaced after a title («il sig. Ferrara», «l'avv.
  Messina», «AVV. FERRARA») and before a first name («Ferrara Antonio», «FERRARA ROSA, nata a…»). Before, it stayed
  real and only the first name changed. After «a», «di», «per» it is still the town.
- Lists of recipients written «Surname, Name» («Destinatari: Rossi, Mario; Verdi, Anna») are replaced in full, also
  when the surname is a common word. Before, «Verdi» stayed real next to a fake first name.
- The parties of a case («causa Rossi c/ Bianchi», «Ferraioli c. Amendola») are replaced as surnames. Before, they
  stayed real. Entities and accounting words around «c/» («INPS c/ Comune», «conto c/ corrente») are left alone.
- Names of four words («Maria Grazia Esposito Abate», «Anna Maria Russo Spena») and a double surname before the first
  name («Russo Spena Paolo») are replaced in full. Before, one word stayed real.
- A capital letter with a dot at the start of the next line («Mario Rossi↵P. IVA …», «N. ordine», «S. Giorgio») is no
  longer read as the initial of the surname at the end of the line above. Before, the label became «A. IVA». Lower
  case letters («Ferraioli c. Amendola») are no longer initials either.
- The surname «Gentile» is replaced after a title or a first name («il sig. Marco Gentile», «GENTILE ANNA, nata a…»)
  and in its other mentions in the same text. The greeting («Gentile Mario,», «Gentile cliente») is left alone.
- Surnames that are months («Agosto», «Gennaio», «Maggio») are replaced next to a first name or a title («il sig. Dino
  Maggio», «AGOSTO ANTONIO, nato a…»), and alone with a capital letter in the same text («Agosto ha firmato»). Months
  in dates («12 Agosto 2024», «a Maggio») stay as they are.
- «Ricci Maria», «Esposito Maria» (a surname that is also a male first name, before a female first name) are read as
  surname and first name. Before, Ricci became a male first name and Maria a surname in the whole session.
- In lists of people («La sig.ra Anna Bianchi e il sig. Luigi Verdi») the title right before the name gives the
  gender of the fake. Before, the man after «il sig.» got a female first name.
- A surname with a space after the apostrophe («D' Angelo», «D' Amico») is replaced. Before, only the first name
  changed.
- IBANs, card numbers and VAT numbers with double spaces, tabs or non-breaking spaces between the groups («IT80  X030
  6909 …», «Carta:\t4532\t0151 …», «P.IVA 029  8765  4320») get a fake with the same spacing. Before, they stayed
  real, or became a placeholder ⟦S…⟧ with non-breaking spaces. Columns of amounts separated by tabs are left alone.
- A phone number after «Tel.» with an OCR «O» in the area code («Tel. O89 223344», «Tel. O89.22.33.44») is replaced
  in full. Before, it stayed real or became «O⟦S1⟧».
- E-mail addresses with mixed case («Mario.Rossi@gmail.com», «mario.rossi@tiscaIi.it» with the OCR «I») get a fake
  with capitals in the same places and come back exactly. Before, they always became a placeholder ⟦S…⟧.
- A tax code split into groups and misread by OCR at the same time («BRBLCU90E41 F2O5G») is replaced in full. Before,
  the last group (the town of birth) stayed real.
- Foreign phone numbers written in groups («+41 79 555 12 34», «+33 1 42 68 53 00», «+40 721 234 567») get a fake
  with the same country code and groups. Before, they stayed real or became a placeholder ⟦S…⟧.
- Usernames and social handles after their label («username gbertolini75», «l'utenza giovanni.bertolini», «Login:
  gbertolini», «Telegram @gbertolini») are replaced, and a known surname inside them gets its fake. Before, they
  stayed real or only the first name changed. Common words after «login» or «utente» are left alone.
- Tax codes, e-mail addresses and IP addresses inside a URL («…/pratica?cf=BRTGNN75M12F839I», «?email=…»,
  «http://93.41.207.18:8080/admin») get the same fake they get outside it, and the whole URL comes back exactly.
  Before, the URL stayed real, or became a placeholder ⟦S…⟧ when a name in it changed.
- A health card number written in groups («80380 00000 12345 67890») and an electronic identity card as printed
  («CIE n° CA 12345 AB») are replaced in full. Before, only the first group changed or nothing did.
- MAC addresses («00:1A:2B:3C:4D:5E») and IPv6 addresses, full or shortened («fe80::1ff:fe23:4567:890a»), get a fake
  of the same shape. Before, they stayed real, «Indirizzo MAC 00» became a fake street, or one group was garbled.
- A birth date misread by OCR with «/» or «-» («nata il 0l/05/1990», «nata il 12-O4-1968») becomes a valid fake date,
  like the same date with dots. Before, it was changed digit by digit like a case number («1l/81/1990»): an impossible
  month and the real year.
- A town hyphenated at the end of a line after «nata a» («nata a Mi-\nlano il …») is replaced in full and the birth
  date after it moves. «nata» split by a hyphen or by OCR spaces («na-\nta a», «nat a a») still introduces the birth
  date. Before, half of the town and the birth date stayed real.
- A date with the month in letters between slashes or hyphens («scadenza 12/mar/2024», «15/GIU/2024», «il 3/Apr/24»,
  log lines «[12/Mar/2024:10:22:01 +0100]») is a date, not a case number. Before, it became an impossible date
  («60/mar/2024»); now it stays as it is when only birth dates move, and moves like the other dates otherwise.
- A name misread by OCR with «0», «1» or «l» («Sig. Mari0 Rossi», «MEMOLI SlMONA») is replaced in full the first time
  it appears. Before, it was only replaced if the person was already known with the clean spelling.
- In a CSV with commas, an e-mail address after other cells («Esposito,carmela.esposito@pec.it») gets a fake and the
  cells before it stay as they are. Before, the cells were taken as part of the address and the whole row became a
  placeholder ⟦S…⟧.
- A tab after a street or a postcode is a cell boundary: «Via Mazzini<TAB>102» and «80121<TAB>Napoli» get a fake
  street or town and keep their columns, and the header «Via<TAB>Civico» stays as it is. Before, the street became a
  placeholder ⟦S…⟧, or swallowed the next column («Via Mazzini<TAB>Eboli» gave «Via del Gelso»). A postcode alone in
  its own table cell still stays as it is, like the other number cells.
- Address books of a few hundred rows no longer take minutes when many rows need a placeholder: the return check
  compares altered blocks row by row instead of character by character.
- Tables with two columns separated by «;» or «,» («Cognome;Nome», «Nome,Cognome») and tables with «|» but no leading
  border («Nome | Cognome | Tel») replace the first names and surnames in their rows. Before, they stayed real.
- The address-book form «Rossi, Mario» («Partecipanti: Rossi, Mario; Bianchi, Anna», «"Bianchi, Anna" <…>») replaces
  the surname too. Before, only the first name changed. A town or a word before the comma («Grazie, Anna») is left
  alone.
- A label after a name on the same line («Nominativo: Galdi Anna Qualifica: impiegata») is no longer read as part of
  the name. Before, the label became the fake surname and the real surname stayed.
- Names in CSV cells separated by «;», «,» or «|», also between quotes («STANZIONE FELICE;8;6», «| STANZIONE FELICE
  | 8 |», «Bertolini;Giovanni;333…», «"Rossi","Mario",…»), are replaced like names in cells separated by tabs.
  Before, they stayed real. Prose with semicolons is left alone.
- Abbreviated street prefixes («V.lo San Mandato 4», «Lgo», «L.go», «Vle», «Pza», «Pzza», «P.le», «P.tta», «Trav.»,
  «Vic.», «Fraz.», «Str.») are recognised, and the town after the comma moves with the street. Before, the address
  stayed real or the prefix was swallowed («Indirizzo: Lgo Sbarra 14» gave «Indirizzo: del Gelso 42»).
- A document number with the year after the slash («Fattura 0815512/2023», «Pratica n. 3331234/2024») is no longer
  taken for a phone number: it is handled like other references with the year, and the year stays. Before, the year
  became a meaningless number («0701815/9083»).
- A first name or surname split by an OCR space («il sig. Gen naro Esposito», «dr. Fran cesco Neri») is replaced in
  full. Before, only the first piece changed and the rest of the name stayed real.
- A name hyphenated at the end of a line («la sig.ra Lu-\ncia Barbieri», «Lucia Bar-\nbieri») is replaced in full,
  keeping the hyphen and the line break. Before, the name stayed real or became a mix of real and fake pieces.
- A name written with spaced letters in a PDF («S I M O N A   M E M O L I», «M E M O L I  Simona») is replaced with
  a fake written with the same spacing. Before, it stayed real.
- Form fields «Cognome» and «Nome» rendered as text («Cognome Barbieri Nome Lucia», «Nome: Gennaro Cognome:
  Pappalardo», one label per line) replace both the surname and the first name. Before, the surname stayed real.
- E-mails, chats and notes: Romanian names with comma-below letters («Ștefănescu», «Bianca Țurcanu») are recognised;
  a phone number with «0039» or with the area code in brackets («(081) 5551234») gets the same fake as the bare number;
  the same e-mail address in upper and lower case gets one fake; addresses written as «mario punto rossi chiocciola
  gmail punto com», «m.rossi(at)libero(dot)it» or split across a quoted «> » line are protected; protocol numbers with
  the year in front («prot. n. 2018/197348») stay real with public deeds on; restoring no longer alters dates that
  contain a fake file number («03/11/2024»); «Samsung», «Wed», «Gentile» in quoted replies are no longer taken for
  surnames; known first names and surnames written all in lower case («gaetano ha detto», «domenico iovine») come out
  fake and come back, unless they are ordinary words («rosa», «gallo»); lower-case street addresses with a house
  number («via posillipo 124») are protected, while «va via 3 giorni» is left alone; common West African, Filipino
  and Chinese first names are recognised; foreign street addresses of foreign clients («Rue Carnot», «ulica
  Floriańska», «Calea Victoriei») are protected; e-mail domains split by OCR («rossi@ali ce.it») are protected.
- English texts with many phone numbers no longer fail with «nessun valore finto libero per il tipo TELEFONO» once
  the few hundred numbers reserved for fiction (555-01xx, 07700 900xxx) are used up.
- «Gentile H. Müller,» no longer makes «Gentile» a surname (which then changed every «Gentile» of the session); a
  known first name that is also an English month or weekday («Jun», «Mar») is left alone inside dates («17 Jun
  2025»); «Reg . UE 2016/679» with the OCR space stays real in mixed Italian/English texts; an OCR-split heading
  («VERB ALE DI RIUNIONE») is no longer taken for a person.
- An Italian mobile number in an English text («call Mario on 340 177 7355») is protected and gets an Italian fake
  (before it stayed real, or got a US «555» fake that later showed up as «+39 212 555 0117»); a street with its prefix
  in an e-mail signature («Traversa Scarpetta 29 - 00100 Roma») gets the same fake as everywhere else; law
  references split by OCR («Reg. U E 2016/679», «R eg. UE», «d .lgs. 286/1998») stay real; «Ufficio Immigrazione» and
  other public offices are no longer learned as surnames; «<Media omessi>» in exported chats is no longer the US town
  of Media; «la sig.ra Blessing Okonkwo» is recognised, and a known chat sender is replaced even when the name is
  also an English word («[08/10/24, 13:42] Blessing: ok»).
- Letterheads of law firms: two phone numbers in a row («Tel. 089.2345671 089.2345672», «089.234567 - 234568»,
  «84100 089.234567 - 234568», also in a line with wide column spaces) are all protected; before, the second one
  stayed real or kept its real digits behind a fake area code. E-mail addresses spread letter by letter by PDF
  extraction («m a r i o . r o s s i @ e s e m p i o . i t») or with a space after a dot of the domain
  («mario.rossi@esempio. postacert.it») are protected and come back exactly.
- «Della Corte Antonio» is a person, not the street «Corte Antonio» followed by the town «FYI».
- A heading split by OCR («RICEV UTA DI AVVENUTA CONSEGNA») is not a person.
- An e-mail with spaces around «@» and a domain split by OCR is protected as a whole.
- In English texts, a capitalised word at the start of a quoted line («> Ho parlato…») is no longer learned as a
  surname.
- In English texts, «to», «by», «from» or «cc» at the end of a line no longer introduce a name on the next line
  («… solleci to⏎Gentile Vitale Francesco»).
- A first name that is also an English word («Blessing») is replaced when it is the chat sender or stands next to the
  known surname («Blessing Okonkwo», «Okonkwo Blessing»).
- «María» no longer stays real when «Maria» is already known: a Spanish accent on «i» or «u» next to another vowel
  is accepted as the same name.
- Bank statement descriptions: an abbreviation after a name («BONIFICO SEPA DA ROSSI MARIO CAUS: …», «SOCIO ROSSI
  MARIO CF …») became the fake surname while the real surname stayed in clear; «A FAVORE DI ROSSI MARIO» made «DI
  ROSSI» a different person with another fake surname; a surname that is also a town before a first name («DA FASANO
  ANNA», «Cognome: Ferrara») stayed real or became a fake town.
- Bank codes: «ABI<TAB>03545<TAB>CAB<TAB>39097» (spreadsheet cells) and the F24 «codice banca/poste/agenzia 08776
  CAB/sportello 34840» left the CAB real or turned «CAB» into a town; a VAT number split by a line break after
  «P.IVA» stayed real; the tax code inside an e-invoice file name («IT<tax code>_00012.xml») stayed real.
- Amounts after «documento» or «fattura» («Totale documento 15467.33», «Totale fattura 1.234,56») were changed as
  document numbers.
- In table rows, invoice numbers with letters or a prefix («FATT. 315/E», «FPR 253/22», «FT 2023/05784»,
  «2022-FE-000448») stay identical; a ledger word that is also a town («13.02.002 Soci c/versamenti») and the sheet
  name in «[[foglio Foglio1]]» are no longer changed.
- «A FAVORE DI DESIDERIO RAFFAELE» (a first name used as surname) no longer makes «DI DESIDERIO» a surname; a known
  surname with a particle («Da Desiderio») no longer swallows the preposition in «bonifico da DESIDERIO NICOLA»; the
  surname «Della Corte» is no longer read as the address «Corte Giuseppe».
- Tax forms: fields without a colon («2 Cognome CAMMARANO  3 Nome GELSOMINA» in the CU, «cognome, denominazione o
  ragione sociale PISAPIA   nome FEDERICA» in the F24) stayed real; «Cap 80100  Indirizzo VIA INDUSTRIALE» made
  «Indirizzo VIA INDUSTRIALE» a town; an uppercase first name outside the curated list right after a payment
  description («VS DISPOSIZIONE DI BONIFICO A: VALLE GELSOMINA») stayed real.
- «BON. DA VINCENZO RIVA PER FATTURA N. 2020-FE-047888» was read as the address «RIVA PER FATTURA N. 2020» with the
  town «FE» (the person stayed real); «ESTR EMI DEL VERSAMENTO» (OCR) made «DEL VERSAMENTO» a surname; an OCR-damaged
  VAT number («39686I80587») was read as a postcode and a town; a tax code printed in the F24 boxes («R V I V C N 4 4
  D 1 3 H 7 0 3 Q») stayed real.
- A street first seen in capitals («VIA INDUSTRIALE 12») and later in normal case («via Industriale 12») came back as
  a placeholder; a known street name inside a company name («Lavanderia Industriale Aurora S.r.l.») was changed.
- An uppercase name alone in a table column («BRUNO NUNZIA», «APICELLA GIANPAOLO ANGELO») stayed real when its first
  names were outside the curated list; «VIA ROMA» followed by an amount in the next column took the amount as street
  number and changed it; the OCR form «codice banca/p0ste/agenzia» of the F24 left the bank code real.
- More names in ledgers and registers: «Bonifico a Riva Loredana» (not the street «Riva Loredana»), «DELLA CORTE
  ROSA» followed by an amount column, «Crescenzo Ricci» (a first name outside the curated list), «A FAVORE DI TORTORA
  GELSOMINA PATRIZIA» (a surname that is also a town), «RUSSO GENNARO» in a shareholder register followed by a tax
  code starting with «RSS» (no longer read as a company form «SS»), «CAB/sp0rtello» (OCR).
- «PEC» (certified e-mail) after «a» or «41/A» became a town; a spreadsheet cell holding only an invoice number
  («102/2019», «FPR 157/19») could come back as a placeholder when the same number had been replaced elsewhere.
- A short date alone in a table cell («15/09», «12/10») is a date again, not an invoice number: with `date=True` it
  was left in clear. Cells with a document prefix («FT 12/10») or a number that is not a day and month («157/19») stay frozen.
- «Bonifico a Riva Vincenzo Maria» in a ledger was read as a street («Riva …») followed by first names, so the
  person came back as a placeholder; «Corso Vittorio Emanuele» is still a street.
- «BON. DA LUCIA BARBIERI», «BONIFICO DA MARIO ROSSI»: «DA» + first name was read as one surname («Da Lucia») and the
  payer was left in clear.
- «Rimborso a G. Cammarano», «Rimborso a S. D'Angelo» in a ledger column: an initial and an unlisted surname after a
  payment description were left in clear («S.» was always read as «San»).
- Customer names in printed schedules: a cell like «VOLLARO NUNZIA» or «GRECO CRESCENZO» followed on the same row by
  a VAT number or tax code is a person even when the surname is unlisted or is also a place; «Memoli Simona Assunta»
  (surname, first name, second name) kept the unlisted surname.
- F24 read by OCR: the bank code after «c0dice banca/p0ste/agenzia» (zero for «o») stayed in clear.
- In printed ledgers and schedules, an OCR-damaged VAT number without label («4720l986O32») is replaced; a cell
  holding only a document number («288/P», «2019-FE-037114») and an OCR-damaged invoice number («Fattura n.
  6I6/2022») stay identical instead of being changed or turned into placeholders.
- Large spreadsheets are about 30% faster: overlaps with the untouchable cells are checked with a binary search
  instead of a scan of every cell.
- A tax code right after a name («SOCIO FERRARA ANTONIETTA CF FRRNNT…») made the label «CF» part of the first name, so
  every later «CF» in the session was replaced as a name.
- Common English surnames that are also medical eponyms (Baker, McDonald) are replaced as people again; the eponym after its disease («cisti di Baker») stays.
- Clinical scales that are also towns or surnames (Bristol, Glasgow, Harris…) no longer freeze a following UK postcode or street number.
- `sosia verifica` no longer counts dates as phone numbers left real, nor 11 digits inside a longer number as a VAT number left real.
- Court and legal deeds (OCR-scanned): a birth date after a line break («nata a Eboli (SA) il↵24.07.1976») is moved
  like the others; public offices split by a line break («Agenzia delle↵Entrate», «Tribunale di↵Salerno») and land
  registry and notary offices («Conservatoria dei Registri Immobiliari», «Ufficio Provinciale del Territorio»,
  «Consiglio Notarile», «Registro delle Imprese») stay real, as does a detached section split by a line break («TAR
  Campania, sezione↵staccata di Salerno»).
- Surnames that are months or common words («Maggio Vanessa», «APRILE Diego», «Dott.ssa FIORELLA MARZO»,
  «GIUDICE MATTIA», «Geom. P. Maggio») are replaced when next to a first name, a title or «nato a»; the months and
  words elsewhere are untouched. «Casale», «Corte» and the like next to a first name or a title are a surname, not a
  street prefix. «Nello» next to a surname is a first name. A first name and a surname split by a line break
  («Sig. Edoardo↵Pellegrini») are replaced together.
- Deed numbers written as «RG 7637/2017», «n. 536/2025 R.G.», «Cass.↵n. …» or «al n. 69368 di registro
  particolare» stay real.
- The same city or surname written with a straight apostrophe in one document and a curly one in another
  («L'Aquila», «L’Aquila», «D’Ambrosio») no longer comes back as a placeholder ⟦S…⟧.
- A company whose legal form is on the next line («Officine Meccaniche Sarnesi↵S.p.A.») is recognised, so its name
  is not taken for a surname.
- Birth dates misread by OCR («nato il 2l.02.1965», «11 gennaio I943») are moved like the others and come back
  exactly as written; before, they stayed real.
- «avv. J. Dell'Aquila»: the surname after an initial is read whole, so «Dell» no longer becomes a surname that
  later changes «DELL'EREDITÀ». A heading split by OCR («VERB ALE DI UDIENZA») is not a name and a surname.
- Spreadsheets as tabular text: with `date="nascita"`, the dates in a column headed «Data di nascita» («Nato il»,
  «DOB»…) are moved as birth dates; other date columns stay as they are.
- Unusual characters no longer hide personal data: non-breaking and narrow spaces («Mario Rossi»), zero-width
  characters and soft hyphens inside words, PDF ligatures («Raﬀaele»), full-width letters and decomposed accents
  (NFD) are read as the plain text; outside the replacements the text stays byte-for-byte the same. On restore,
  citations and offices kept on the way out («INPS DI SALERNO») are found the same way, so a city name that
  later became a fake for another city is no longer changed inside them.
- A lone surrogate in the text (bad decoding, JSON «\ud83d») stopped pseudonymization and saving the session.
- Placeholders already written in the text (a pseudonymized text passed again): new placeholders no longer reuse
  their numbers, so the whole document is no longer swallowed by a single placeholder; their digits are not codes.
- People and birth dates in tables and JSON passed as text (Markdown, CSV with «;», «,» or TAB, spreadsheet text,
  `"nome": "…", "cognome": "…"`) stayed real without prose context; rows with a name and a surname (or a name and
  another personal field) are now registered like spreadsheet columns, and dates under a birth-date header or key
  are birth dates; Markdown rows wrapped by OCR are joined. Phone numbers in comma-separated cells are recognized.
- Large sessions: a known street named like a city, word or famous person («via Roma», «Piazza Dante») replaced that
  word in every later document («Roma, 12 marzo» → «degli Abeti, 12 marzo»); now only next to the street type or a
  house number.
- Restore: a fake case or document number born later («11/2024») no longer alters a real date that contains it
  («08/11/2024» → «08/15/2024»).
- OCR-damaged e-mail addresses stayed real: a space or line break inside the domain («@esempio-p osta.it») or in the
  part before «@» («mario.ros si@…»).
- Birth dates damaged by OCR stayed real with `date="nascita"`: split across lines («nata a Ravenna↵(RA) il
  26/08/1992», «nato a↵Milano», «il↵02/02/1962»), «nat0», «l1» for «il».
- A surname that is also a street type followed by a first name («CASALE ROSARIA», «Riva Marco») was read as a rural
  address and the fake kept the surname («CASALE DELLE CAMELIE»).
- Quadratic times on crafted or unusual input: long runs of spaces or TABs (spreadsheet rows with thousands of empty
  cells, PDF text with wide gaps), very long words (base64 blocks), hyphenated chains and runs of apostrophes took
  tens of seconds; placeholder and person lookups no longer scan the whole map. Very long texts passed whole (hundreds
  of thousands of characters) checked every match against every protected zone: 400,000 characters went from about
  42 to 26 seconds.
- Medical documents (`sanitari="segnala"`, sensitive texts in «fuga» mode): eponyms after a disease, sign or test
  («morbo di Parkinson», «malattia di Crohn», «sindrome di↵Wolff-Parkinson-White», «tuba di Eustachio»), drugs with
  their dose («Sertralina 50 mg», «Sinemet 100/25 mg», «Tachipirina 1O00 mg»), specialties and lab tests
  («Reumatologia», «Vitamina B12», «Sideremia (FE)», «Calcio (Ca)»), blood pressure, scores and clinical codes
  («PA 130/80», «MMSE 18/30», «Glasgow Coma Scale 15/15», «Child-Pugh B», «38,7°C», «CA 19-9», «cod. 332.0») are no
  longer taken for surnames, cities or case numbers. A patient's name next to them is still replaced («test di Mario
  Rossi», «Sig.ra Anna Parkinson»). New module `medicina.py` and word list `lessico_medico.py`.
- With `atti_pubblici=True`, hospitals and health authorities stay real and whole («A.O. dei Colli», «P.O. Martiri di
  Villa Malta», «AORN Antonio Cardarelli», «Fondazione G. Pascale», «Azienda Ospedaliera "Sant'Anna e San
  Sebastiano"», also across a line break); a patient written right after the name is still replaced.
- Birth dates in spreadsheet rows: a date cell in a «Data nascita» column, or matching the tax code on the same row
  (also in a piece of a long sheet without its header), is moved with `date="nascita"`; name and surname matching the
  tax code on the same row are replaced even when they are common words («SCARPA Sabato»).
- «Domenica» and «Sabato» used as first names next to a surname, after a title or a «Nome» label stayed real;
  «Prof.ssa S. Sanna» was read as a saint's name and kept real; «Inf.» and «infermiere» are now titles; «che Sabato
  Colombo, nato a …» is a person even when both words are common words; «Dott. Sabato Lanzetta» stayed real.
- A birth date after a line break («nata a Villadose il↵29-03-1994», «Nato/a a: Pietrelcina↵(BN) il …») or after
  «n.» next to a tax code written in groups or with a month name («n. 16.01.1995 C.F.: CNT DNT 95A16 H097V») stayed
  real. A town name running onto the next line after a postcode («81337 CANCELLO ED↵ARNONE») raised an error.
- «Dr.ssa» and «DR.SSA» are titles («MMG Dr.ssa Leone» stayed real).
- Phone numbers misread by OCR («Tel.: 366 6I23413», «0894l13229») became placeholders or were half replaced.
- Multi-word towns («San Giorgio a Cremano», «Capriati a Volturno», «San Pietro al Tanagro», «Fiorano↵Canavese»,
  «res. a», «nata il 3-4-1950 in …», «Nato/a a: …», «81975 CAPRIATI A VOLTURNO») were replaced in pieces or left
  partly real; «Montefalcone di Val Fortore» became «Montefalcone di» plus a fake person; «San Mango sul Calore
  (AV)», «Comune di nascita: SANTA CROCE DEL SANNIO» and «Santa Maria la Carità» stayed real in whole or in part.
- A second first name at the end of a sheet cell («Rizzo⇥Donato Enzo⇥…») stayed real; «Federica Corti (C.F.
  CRTFRC…)» was not matched with its tax code because «Federica Corti» was read as one first name.
- Town names with an elided article («Valle dell’Angelo», «82532 Fragneto l'Abate (BN)», «Sant'Angelo d'Alife») were
  replaced only in part.
- Spreadsheets and ledgers passed as tabular text (cells separated by TAB, or columns separated by wide spaces as in
  printed ledgers): cells holding only a number (amounts, invoice and document numbers, days, rates, account codes
  such as «20.05.001»), cell references («B12», «C3:C40», «Foglio2!B16») and invoice or document numbers in
  descriptions («Fattura n. 120») are never changed, on the way out or back, even when an older map already holds the
  same number as a code. Before, they became fake codes, phone numbers across two cells («00\t23704.45»), impossible
  dates («2018-68-01») or placeholders swallowing whole lines. Date cells stay valid dates (moved only as the
  configuration asks). Names in the cells are still replaced.
- Ledger words printed in capitals or as headings («RATEI PASSIVI», «ERARIO C/IVA», «GIROCONTO», «Contropartita»,
  «Pag.») are no longer taken for surnames, also in «fuga» mode.
- «Foglio2!B16»: the sheet number is not a cadastral sheet.
- The same company got different results in different documents (or copies of the same deed): kept real in one,
  partly turned into a person's name in another («EDILTECNICA↵GIORDANO s.r.l.», «la Ediltecnica Giordano»), and then
  changed everywhere. Company names seen with their legal form are now remembered in the session (saved with the
  map) and every variant is one unit: case, without «S.r.l.», split across lines, abbreviated («Ediltecnica G. srl»),
  or in front of the same VAT number. With `aziende=False` they stay real and whole (only the surname of a person
  already replaced elsewhere still changes); with `aziende=True` all variants share one fake name.
- «Russo & C. S.n.c.», «Esposito e Figli S.n.c.»: the partner's surname stayed real with `aziende=True`.
- VAT numbers next to an untouchable name («Villa dei Fiori S.r.l., P.IVA …») stay real, also when they appear alone
  in later documents; the others keep getting a valid fake (a VAT number already replaced keeps its fake).
- Bank codes written on their own («ABI 05428 CAB 76170», «cod. ABI») and account numbers after «c/c», «conto
  corrente», «CC» («c/c 1000/00012345», «c/c n. 12345/67») stayed real or kept their last two digits.
- Fake landline numbers kept the first two digits of the area code («089…» → «08…»), so the area of the real number
  could be guessed; now only the leading 0 is kept.
- Tax codes after a label («C.F.», «CF», «cod. fisc.», «codice fiscale») are replaced also when split by dots, spaces
  or a line break («B.L.L.M.R.C…», «C.F.:\nBLLMRC70A01\nH703I»); before, part of the real code stayed.
- Tax codes damaged by OCR (O for 0, I or l for 1) became a random string that was not a tax code: now they get a
  valid fake code of the same fake person (same name and birth, another municipality), always the same for the same
  spelling, and the restore gives back the damaged original. A spaced tax code («BLL MRC 70A01 H703I») now also
  matches the fake name of its person.
- A known person read badly by OCR («Espos1to», «ESPOSlTO», «Esp osito», «E sposito») stayed in clear or got a
  second alias: now it gets the same alias with the same defect («Zanard1», «Zan ardi»), so the person keeps one name
  through a long document, and the restore gives back the original spelling.
- A placeholder ⟦Sn⟧ on one half of a name no longer leaves the other, real half next to it («Mario ⟦S9⟧»): the
  placeholder takes the adjacent name words that were not replaced.
- A file number written with spaces («1123 / 2019») next to the same number without them became two placeholders:
  now it gets the same fake number and comes back with its spaces.
- A listed surname that is also a town after a first name («Ditta individuale Mario Ferrara», «Anna Messina»)
  stayed real; a known surname of this kind no longer replaces the town after a preposition («per Ferrara»).
- Surnames in the names of professional firms («Studio Legale Amato», «Studio legale Rossi & Bianchi», also in an
  e-mail header) are replaced; firms named by a common word («Studio Medico Pediatrico») stay.
- New option `atti_pubblici` (off by default): public bodies and court offices with their place ("Tribunale di
  Salerno", "ASL Salerno", "ASL SA/1", "INPS di Salerno", "Comune di Salerno") and the numbers of deeds (judgments,
  R.G./N.R.G./RGNR case numbers, DGR/DGRC resolutions, decrees, repertory, protocol), also with OCR errors, stay real
  and identical in every document. A person's place of birth or residence is still replaced.
- A city that is also a surname ("Salerno") became a surname in one place and a city in another of the same text.
- Names of public offices, trade associations and unions ("Ufficio Tecnico Erariale", "Confcommercio", "FIMMG"),
  forms of address to the judge and closing formulas of expert reports ("Con Osservanza", "Tanto Dovevasi") are never
  surnames, also in «fuga» mode; "Repertorio N. … Raccolta N. …" no longer becomes a city.
- Repertory and collection numbers of a deed stay real in every spelling ("Rep. n. 4521", "repertorio 4521", "Racc.
  789", "Raccolta N. 789"): before, one form was replaced and another stayed real next to its alias.
- A file number with spaces ("Pratica n. AB 123 / 2020") stayed real while "AB123/2020" was replaced; both now get the
  same alias, each in its own spacing.
- The NER model no longer turns words of the legal lexicon ("GIUDICE ISTRUTTORE") into surnames.
- Compound municipality names with "de'" ("Cava de' Tirreni") are replaced whole, not half.
- Supreme Court joint sections written "Sez. U" are recognised as a precedent and left unchanged.
- With `date="nascita"`: years and dates misread by OCR ("2O20", "I5/O3/2015") stay real instead of becoming random
  letters; the year inside a case number with a suffix ("5678/2019-A") or misread by OCR ("5678/2O19") stays real, and
  the number has the same alias as in "5678/2019".
- "Sentenza n. 1234 / 2021" (spaces around the slash) after "n. 1234/2021" ended in a ⟦S…⟧ placeholder; a case number
  alias could look like a year ("1964") and also end in a placeholder.
- Names with Eastern European letters (Latin Extended-A/B: «Ştefan Rădulescu», «Wiśniewski», «Petrović», «Yılmaz»,
  «Łęcka») were not recognised at all, also in «fuga» mode.
- The prefilter declared clean a short text with a first name in lower case after a greeting or a relative
  («ciao marco», «zia carmela»), or with a known person written in lower case («mario rossi»): they went out in clear.
- Texts over 6000 characters: a sentence split after a title («Ieri il sig. | Brafumi…») separated the title from an
  unknown surname, which stayed in clear.
- Surnames that are also common words are read after a title and a first name («il sig. Mario Gamba», «la sig.ra Anna
  Inglese», «il sig. Paolo Sabato»); a first name followed by a listed surname that is also a word is a person at the
  start of a sentence too («Ilaria Esposito», «Pierpaolo Romano»). Such a surname still spreads only with a title, a
  first name or an initial next to it, and the leak check in «fuga» mode now follows the same rule.
- A known surname that is also a word is replaced next to an initial («L. Verdi», «M.T. Verdi», «Verdi L.»).
- Known first name and surname with different case («mario ROSSI», «Mario rossi»): the lower-case half stayed real.
- Irish surnames with «O'» («O'Connor», «O'Brien») are read as one surname.
- A known first name that is also a word no longer replaces set phrases («In Fede», «Buon Natale»).
- Years in words: 1980s and 19x8 years are written with the elision («millenovecentottanta») and read in both forms;
  before, the real year of birth stayed.
- Number plates after «targa», «targato», «tg.»: motorcycles («AB 12345»), mopeds («X2B4CD»), old plates with the
  province («MI 5A1234»), lower case and hyphens («ab123cd», «AB-123-CD»).
- Initial after the surname with a comma («Rossi, M.»): the real initial stayed, and «Bortolin, G.» was restored with
  the fake initial.
- Regional laws cited with the region («legge regionale Veneto n. 12/2005», «L.R. Lombardia», «legge della Regione
  Campania») are left unchanged, like the other law references.
- date="nascita": a fake birth date rewritten by the model in another form («18 luglio 1973», «1973-07-18») is restored.
- `Sessione.unisci` (concurrent saves) lost the other writer's birth dates (`nascite`) and seen real dates
  (`date_vere`); they are now merged, and two different fakes for the same birth date are reported as a conflict.
- EML: headers of a message forwarded as an attachment (message/rfc822), `text/calendar` and other text parts
  without a file name, and the Organization, Resent-*, Errors-To and Return-Receipt-To headers were left in clear.
  Non-text parts without a file name are now treated as attachments (removed when they cannot be handled).
- DOCX: custom properties (`docProps/custom.xml`), `cp:category` and `cp:contentStatus`, `customXml/item*.xml`, the
  glossary, SmartArt, charts (titles and text caches), embedded chart workbooks, image alt text (`descr`, `title`)
  and `mailto:` in `w:fldSimple` were left in clear.
- XLSX: print headers and footers (codes like `&L`, `&P` kept), text boxes and shapes in drawings, chart text caches
  and titles, pivot cache items, `mailto:` hyperlinks in sheet relationships and the hyperlink `display`/`tooltip`
  were left in clear.
- XLSX: phone numbers, VAT numbers and other numbers of 9+ digits stored as numeric cells were left in clear; they
  now get a numeric fake (the column header gives the context) and restore exactly.
- XLSX: durations and times of day (`[h]:mm`, built-in formats 18-21 and 45-47) were shifted like dates.
- PDF: a placeholder ⟦S…⟧ was written as «?S1?» (not in WinAnsi) and its real text was lost on restore; it is now
  written as ‹S1› and restored. Other characters the PDF font cannot show are reported.
- TXT/CSV/MD in cp1252: a placeholder ⟦S…⟧ stopped the whole document with UnicodeEncodeError; the output falls
  back to UTF-8 with BOM, with a warning.
- JSON: keys that are data (a codice fiscale, an e-mail, an IBAN used as an index) were left in clear; schema keys
  are unchanged.
- Options given for a session that already exists (CLI `pseudonimizza --sessione`, proxy, `sessione_bloccata`) were
  silently ignored: `--fuga` on an open matter still let uncertain names out. Options that protect more (`--fuga`,
  `--aziende`, `--sanitari sostituisci`, random IBAN bank, a shorter `--scadenza-ore`, not declaring today) are now
  applied to the session and kept; weaker ones keep the saved setting with a warning; a different `--date` stops with
  a clear error (it would change what the map means). Restoring is not affected.
- Proxy: tool and output schemas now protect every string except structure and field names, so `title`, `pattern`,
  `$comment` and the web search `user_location` (city, region) no longer reach the provider in clear.
- Proxy streaming: when the provider sends an `error` event mid-stream, closes the stream without the closing events,
  or drops the connection, the text held back for restoring is now sent (restored) instead of being lost; a dropped
  connection ends with an error event.
- Session names: Windows device names with superscript digits («COM¹», «LPT²») no longer crash CLI and proxy; an empty
  `X-Sosia-Sessione` header gets a 400 with a clear message instead of a 500.
- `--scadenza-ore` above ten years is refused with an argument error instead of an `OverflowError` traceback.
- «nessun valore finto libero per il tipo CF»: two real codici fiscali of the same person (an omocodia variant, or a
  wrong check character in the document) were mapped to the same fake, so the second document could not be saved.
  When the computed fake is taken, Sosia now invents another valid codice fiscale (same sex and birth year while
  possible); the first choice is unchanged, so existing maps keep their fakes.
- Names left in clear: surname written before the first name («Bracalenti Giuseppe»), surname followed by an
  initial («Pelavecchi R.», «ROSSI M.»), both letters of double initials («A.M. Bianchi»), a second given name after a
  first name at the start of a text («Paolo Maria Bianchi»).
- A known name written another way is now found: without accents or with an apostrophe accent («Nicolo», «NICOLO'»
  for «Nicolò»), with the other apostrophe («D’Amico» / «D'Amico»), in lower case next to the other half of the name
  («mario rossi»), and inside file names («Zampetti_Elvio_referto.pdf»).
- Codice fiscale and IBAN written in groups or in lower case («FRR CRL 85M41 G482X», «it60 x054 2811…») are replaced.
- The first name in an e-mail address whose surname was already known («ubaldo.desantorio@…») is replaced too.
- The short-year form of a known case number («812/23» after «812/2023») gets the matching fake.
- Left unchanged as they should be: «SS.UU.», EU Court case numbers («C-311/18»), hospitals and clinics
  («Ospedale Maria Vittoria», «Clinica Villa Serena»), wards («Medicina Interna»), «Fraz.», «Piano Terra», and the
  ABI/CAB bank codes.
- A cached result is reused only if it still restores identically: a fake created later could match a real word of
  an earlier text («Il fiume Ottolini») and change it on restore.
- The same piece of text always gets the same placeholder ⟦S…⟧, also after saving and reopening the session.
- XLSX comments were left in clear: legacy comments (`xl/comments*.xml`, text and `<author>`), threaded comments and
  their people (`xl/persons/*.xml`, display name and user id) are now replaced, with the same alias as the cells, and
  restore exactly.
- DOCX: authors of tracked changes and comments (`w:author`, `w:initials` on `w:ins`, `w:del`, `w:comment`…),
  `word/people.xml`, `mailto:` targets in `word/_rels/*.rels` and `HYPERLINK "mailto:…"` fields were left in clear. They
  now get the same alias as the body text; initials follow the alias when they were the initials of the real name.
- XLSX formulas kept the real sheet names after the sheets were renamed (a leak and a `#REF!`), and unquoted references
  (`Bianchetti!A1`) were never handled. Sheet names are now decided first; quoted, unquoted and 3-D references in cell
  formulas, defined names, chart series, pivot sources and `docProps/app.xml` follow the same table.
- XLSX sheet names were cut to 31 characters, so a long alias restored as a different name. A fake name Excel would
  refuse (over 31 characters, `[]:*?/\`, a duplicate) becomes a short session placeholder `⟦Sn⟧` that restores the
  exact original name.
- Date markers (`⟦TERMINE:…⟧`, `⟦SCADENZA:…⟧`, `⟦GIORNI:…⟧`, `⟦ETA:…⟧`) undid the session shift on every date: with
  `date="nascita"` or `date=False` a deadline on a real date came back off by the shift. The shift is now undone only on
  shifted dates (with `date="nascita"`, only on fake birth dates).
- `date=False`: dates were no longer recognised, so "il 03/04/2026" could be replaced as a phone number. Dates are
  recognised again, and left real.
- Relative dates in texts without personal data ("Il 2 u.s.", "Entro il 15 p.v.", "lunedì 14.", "the 3rd of next
  month") came back altered: the text was returned unchanged but the restore shifted them. Restore of the output is now
  always identical, also in a session with a map. Relative dates written by the model are read against the fake today.
- A birth keyword ("nato", "Data di nascita", "DOB", "classe") now applies only to the first date after it, with no other
  date or sentence end in between: "Data di nascita: …. Data visita: 03/04/2026" no longer shifts the visit with
  `date="nascita"` nor gets an age note. More birth forms are recognised: "(n. il …)", "D.N. …", "n. a Roma il …", a long
  place name ("nato a San Giovanni in Persiceto (BO) il …"), "il giorno …".
- "14 marzo del 1961", "il giorno 14 del mese di marzo 2026", Roman months ("14 III 2026", "14.III.2026") and numeric
  ranges ("3-5/03/2026", before replaced as a case number with month 25) are read as whole dates. "29 febbraio" without a
  year no longer becomes the 28th.
- The date of our own judgment inside a citation ("Sentenza n. 1234/2026 del Tribunale di Roma del 14 marzo 2026") was
  left real while its number was replaced; it now follows the shift of the other dates.
- Two spellings of the same date ("14/3/2026" and "14/03/2026") no longer collide into a placeholder: numeric dates keep
  the original zero-padding style.
- `date="nascita"`: a fake birth date could equal a real date seen in another text, and restoring that text then changed
  the real date. Fake birth dates now skip real dates already seen (by whole weeks), the same birth date always gets the
  same fake, and both are saved with the session.
- A session file that could not be opened (another passphrase or Windows user, truncated or damaged file) was silently
  replaced by an empty session in the proxy and then saved over the original: the map was lost and old fake text came
  back with the wrong real data. Now the request fails with a clear JSON error (HTTP 500), the CLI stops with a message,
  and the file is never overwritten nor deleted (`CassaforteIllegibile`). An expired session is deleted only after it has
  been decrypted (its own authenticated expiry), never when it fails to open.
- Two programs saving the same session (a batch job and the proxy, or two CLI runs) lost each other's entries, and the
  proxy never re-read a file changed by someone else. Load, change and save now run under a per-session lock file
  (works across processes, a stale lock is broken after 5 minutes); `salva` merges what is on disk when the file
  changed since it was loaded, keeps the saved entry when the two copies disagree and raises `ConflittoSessione`
  instead of dropping it; the proxy re-reads a session whose file changed and saves before forwarding. New
  `Cassaforte.sessione_bloccata(name)` context manager and `Cassaforte.blocco(name)`.
- Similar session names shared one file ("pratica-20241" and "pratica-2024/1"; names cut at 64 characters). Names that
  are not already safe now get a readable prefix plus a hash of the full name; files saved under safe names keep their
  name. Names made only of symbols ("...") work.
- Concurrent saves on Windows failed with `PermissionError` (shared `.tmp` file): unique temporary names and retries.
- OpenAI chat streaming: when the last chunk carried both text and `finish_reason`, the held-back tail came out before
  that chunk's text.
- Proxy fields that went to the provider in clear: Anthropic `stop_sequences`, OpenAI `stop`, `name` of assistant,
  system and developer messages, `citations` (`cited_text`, `document_title`) of text blocks sent back in the history.
  Citations in responses (also `citations_delta` while streaming) are restored.
- CLI: `ripristina` and `oggi` on an expired session print a clear message instead of a traceback; `pseudonimizza` with
  the name of an expired session starts a new one; `--scadenza-ore 0` is refused by the argument parser.
- `/sosia/*` endpoints answer 400 instead of 500 to a body that is not a JSON object.
- With `date="nascita"` (real dates, only birth dates shifted) the year inside a case number was still shifted:
  "sentenza n. 1184/2026, pubblicata il 14 marzo 2026" became "n. 4044/2023, pubblicata il 14 marzo 2026". The year
  now stays real; the number is still replaced, with the same alias in every form. Maps saved earlier keep their
  aliases.
- Italian legal language is never touched, by default, without configuration: abbreviations ("Cass. civ.", "Pres.", "Est.",
  "Cron.", "Ill.mo", "Sigg.ri", "c.p.c.", "d.P.R."), statutes in every form ("decreto legislativo numero 231 del 2002",
  "legge 23 dicembre 1994, n. 724", "art. 8 quater, comma 2", "decreto del Presidente della Repubblica 29 settembre 1973,
  n. 600", which was read as an address) and case-law citations used as precedents (court, section, number, date and year:
  "Cass. civ., Sez. 3, n. 9270 del 18/03/2008", "Trib. Milano, 5 aprile 2016, n. 4321", also split across lines by OCR).
  Before, "Cass." became a first name, "Pres." was glued to the surname before it, citation numbers and dates were replaced
  and "Sez. 3" was read as a cadastral section. A citation stays replaced when it is our own case: its number was seen after
  "R.G.", "Cron.", "Rep.", "causa n.", "Sentenza n."; it is followed by "tra le parti"; or it is the decision appealed
  ("avverso la sentenza del Tribunale di …"). A merit court told as "la sentenza del Tribunale di X n. …" is treated as ours.
  Citations and statutes read in the originals come back unchanged even when their city is also an alias.
- "Di", "Del", "De", "Della" are in the surname list: after "Antonio Di Marzio" the word "Di" alone was registered as a
  surname and then replaced everywhere ("IN NOME DEL POPOLO", "Di talché"). Prepositions, articles and conjunctions, also in
  upper case and as OCR writes them ("Dl", "lN"), are never a name on their own; entries already in a saved map stop
  spreading and old texts still restore. A legal abbreviation without the dot ("Pro", "Est") is a surname only next to a
  title or a first name. Compound surnames ("Di Marzio", "DE' MEDICI") are replaced as before.
- "DA" at the end of a line was joined to the name on the next line as one surname; a party written alone on an upper-case
  line with a particle surname ("GIACINTA DE ROSA") was left in clear.
- A word that is both a common word and a hamlet ("DEI SOCI") is a place in upper case or at the start of a sentence only
  with a strong context ("nato a", "residente in", "Comune di", "frazione", postcode, province).
- The same number of our case got different aliases depending on how it was written ("n. 812/2023", "n. 812/23",
  "n. 812 del 2023", "n. 812 del 10/03/2023"): it now has one alias in every form, also with maps saved earlier.
- A common word or an acronym that had entered the map as a surname ("COM" next to a first name, "Cassazione",
  "Sentenza") was then replaced everywhere: "Com'è finita" became "<alias>'è finita", "La Cassazione rigetta" got a
  surname, "SENTENZA N. 3" lost its "N." as an initial. Such an entry is now replaced only where a title or a first
  name says it is a person; an elided word ("Com'è") is never a known surname; short unknown surnames written in upper
  case need the same context. Decided on the word, so sessions saved earlier stop spreading these entries while old
  texts still restore. Rare surnames keep spreading alone and in upper case.
- "Sentenza-Brafumardu" in wiki links and file names was registered as one double-barrelled surname.
- Long sessions: the short alias lists for values no longer run out. Where an alias was given twice ("alias ripetuto":
  cities after 78, streets after 50, companies after 20, pathologies, birth-place codes) or "nessun valore finto libero" was
  raised (postcodes after about 7,750; a case number made only of year-like numbers such as `ZX2016/2041`, which has a
  single possible alias), aliases now come from a reserve: official municipalities, then generated forms. Nothing changes up
  to that point. House numbers on one street and postcodes in one city no longer overwrite each other.
- The cost of a new value no longer grows with the size of the map.
- Legal and administrative texts ("fuga" mode): common words are no longer taken for surnames only because they are
  capitalised or follow a cue across a line break ("SVOLGIMENTO DEL PROCESSO", "Cassazione", "RIGETTO", "LA CTU",
  "Com'è"); a word that the same document also writes in lower case is a word, not a name. People keep being replaced
  whenever a title, a first name or a known surname is there.
- Courts and public bodies: "Corte di Cassazione", "Corte d'Appello di …" are no longer read as streets; the city after
  "Tribunale di", "Trib.", "Corte d'Appello di", "Corte di Appello di", "C.d.A.", "T.A.R. <region> -", "Giudice di Pace
  di", "ASL", "INPS di"… is replaced as a city (never as a surname) with one alias in every form; regions stay.
- "Villa dei Fiori": a surname-like word that opens a name with a particle is an organisation, not a person, also in
  upper case and before "S.R.L.".
- E-mail addresses damaged by scanning or line breaks are replaced: spaces or a line break around "@", a local part
  split by a hyphen at the end of a line, "(at)", a comma for a dot, a space next to the dot of the domain.
- Tax codes written with dots («C.F. P.G.L.R.H.L.8.4.D…», «cod. fisc. F.R.R.G.N.R.8.9…») stayed real when a piece of
  them looked like a law reference («L.8») or a docket label («N.R. 8»), or when the text had nothing else in it; a
  law reference or a deed number is never inside a tax code or an IBAN.
- VAT numbers written in groups after a label («P.IVA 128 153 304 64», «Partita I.V.A. n. 128.153.304.64») stayed
  real; now they get a valid fake with the same grouping, and the restore gives back the original spelling.
- With `atti_pubblici=True`, a house number after a street whose name contains «Repubblica», «Tribunale»,
  «Sentenza»… («Viale della Repubblica, n. 7/B») was taken for a deed number, and the whole address stayed real.
- Short Latin and legal words («pro forma», «PRO-FORMA», «ad abundantiam», «ex», «sub», «ut», «cum», «vs») never
  become a city: once «Pro» had entered a map as a city (from «Pro, 12/03/2021», «PRO FORMA, 12/03/2021», «Pro (SA)»,
  «residente in Pro forma»), every later «Pro forma» turned into a town name. Maps that already hold such an entry keep
  it for the restore, but no longer apply it to new texts. As names, these words count only next to a title or a first
  name («dott.ssa Elvira Pro»).
- A fake city is never a town already seen as real in the same session.

### Added
- `Sessione.verifica_uscita(testo)` and `sosia verifica --sessione NAME FILES_OR_FOLDERS…`: a leak check on texts that
  already went through Sosia. Every IBAN, tax code, VAT number, e-mail, phone number and postal address is counted as
  fake (from the map), REAL LEFT (a real value of the map: a leak) or unknown (never seen by Sosia, or public); real
  values are also searched with spaces, dots and line breaks removed. Only counts are printed; `--valori` prints the
  values, for invented test texts only. The session is read without locking or saving (`Cassaforte.leggi_sola`), and
  the command exits with code 1 when a file holds a real value.
- `aziende="persone"`: replaces only the company names that name a person (partnerships with a partner's name,
  names made only of first names and surnames); limited companies stay real.
- `Configurazione(schemi_intoccabili=(...))`: regular expressions of references never to be touched (about one in five
  8-character hexadecimal ids such as "[fonte:ab12cd34 p.3]" was altered as a code), saved with the session.
- `Configurazione(intoccabili=(...))`: names that are never replaced nor split, in any letter case, saved with the session.

### Changed
- Faster, with byte-identical output (fake text, restored text and saved map):
  - text extracted from PDFs on one line: the letter-date check no longer rescans the whole line for every date
    (3,000 date ranges on one line: about 8 s to 0.4 s);
  - restore runs only the recognizers whose types it reads, and finds values "similar to a fake" with a deletion
    index and a banded edit distance instead of comparing them with every fake;
  - the fake-value pattern no longer tries name branches in front of every digit (128 KB restore about twice as fast);
  - fake tax codes look people up in an index, the lowercase name pattern is compiled once per map state, free fake
    street names are looked up only for new streets, legal zones are not computed twice on the same text;
  - no large set unions per first name or per British house name, no copy of the whole preceding text per signature
    line or per date range;
  - import builds the dictionaries without filling the `norm` cache.
- The in-memory indexes rebuild themselves when the session is reloaded, merged or its lists are changed out of order.

## [0.7.0] - 2026-12-10

### Security
- Proxy: real data could leave in clear through fields and blocks it did not know (`server_tool_use` in later turns, MCP and
  code-execution blocks, custom tool calls, list outputs, tool descriptions, `metadata`, `user`, `prediction`, prompt
  variables, object keys). Every string is now pseudonymised except structural fields, unknown block types included.
- Proxy: requests with a body to unknown endpoints (embeddings, batches, files, legacy completions…) were forwarded in clear;
  they are now blocked unless `--altri-percorsi lascia`. `/v1/responses/compact` is supported.
- Proxy: an OpenAI key sent to endpoints such as `/v1/models` or `/v1/embeddings` was forwarded to Anthropic.
- Proxy: `Origin` was compared by prefix (`http://localhost.evil.example` passed); screenshots in `computer_call_output` were
  not blocked.
- Real dates in file names, paths and compact form (`deed_2025-03-10.docx`, `20250310_deed`) left in clear, revealing the shift.

### Added
- `⟦TERMINE:…⟧` marker: deadlines in days, months or years computed locally on the real calendar, with Italian holidays and
  the August court recess. `--date` also for `sosia pseudonimizza`.
- `scripts/installa-windows.ps1`: one-line install and update on Windows, "Send to" menu for files, `claude-sosia` command.
- English names for commands, options and the main Python API; the Italian ones keep working.
- Proxy: `X-Sosia-Incerti` header (log when streaming) with the number of uncertain spots in the answer.

### Changed
- The distribution is now called `sosia-pii` (`sosia` is taken on PyPI); import and command are still `sosia`.
- Speed with one session reused for many documents: search patterns are compiled only with the map entries that occur in
  the text (in-memory index, never saved, rebuilt on load), so the time per document no longer grows with the map. Same
  output byte for byte.
- Person aliases no longer run out: past the short alias lists (about 490 first names or 1,770 surnames in one session, where
  `alias esauriti` was raised) names come from the extended dictionaries and then from generated forms. Unchanged up to that point.

### Fixed
- Dates such as "3 (tre) maggio 2021 (duemilaventuno)", "3 maggio dell'anno 2021", "03 / 05 / 2021" and "in data 03 05 2021"
  broke the timeline; future dates computed by the model more than two years ahead came back fake.
- New dates written by the model in calendars, file names, code and spreadsheets came back fake. A month, a year or a day
  without a year now follows the matching date in the documents, or is reported as uncertain.
- "18 u.s.", "15 corr.", "30 p.v." are read from the date of the document, never from a birth date; more law references stay
  untouched; judgments quoted by the model keep their date. Timeline on the 400 development documents: 94.6% → 95.2%.
- Deadlines: a "processuale" term that crosses the August recess on the real calendar now shows both dates and is reported;
  `⟦SCADENZA:…; +6 mesi; feriale⟧` counts from the end of the term; "agosto" in "sospensione feriale di agosto" is not shifted.
- Proxy: an Anthropic subscription token (`Bearer sk-ant-…`) is never routed to OpenAI.
- Proxy: the note about dates now follows the client's system prompt; placed first, it made Claude Code requests fail (429).
- Proxy: custom tool calls and MCP arguments are restored, streaming included; invalid JSON and an unreachable provider give
  clear 400/502 errors.

### Earlier
- First public release on GitHub: bilingual README with comparison and benchmark, English and Italian limitations,
  examples (invented documents, library, proxy), `scripts/download_models.py` for the optional GLiNER model,
  `scripts/build_dictionaries.py` to rebuild the official-list extracts, optional GLiNER tests, CI on Windows, Linux
  and macOS. The default model folder is now `$SOSIA_MODELLI` or the user's local data folder.
- The benchmark documents are kept outside the repository, so that future measurements stay blind.
- CLI: no longer fails when the console or pipe encoding cannot print `⟦` (cp1252 on Windows); test added.
- Aliases follow the language and origin of each name: English names in English text get English aliases ("Michael
  Brown" no longer becomes an Italian name), Italian names keep Italian aliases, Italian text always uses Italian aliases,
  and when the origin is unclear the language of the sentence decides. Tests added.
- Places follow the same logic: British and US places get British and US aliases ("Leeds" never becomes an Italian
  town), Italian municipalities keep Italian aliases even in English text ("Verona"), "City, ST" is always American.
  Tests added; on the 400 development documents recall is unchanged and false positives drop from 706 to 694.
- The number of a law quoted with its date ("legge 10 dicembre 2014 n. 162", "D.Lgs. 30 giugno 2003, n. 196") is no
  longer replaced. Tests added.

## [0.6.0] - 2026-10-28

Official lists, used only with context.

### Added
- Extracts of official lists in `sosia/dizionari/` (ISTAT municipalities and localities, OS Open Names settlements and
  roads without a suffix, ONS first names, US Census 2010 surnames, Wikidata Italian names and surnames), rebuilt by
  `scripts/build_dictionaries.py`, which checks the SHA-256 of the downloaded files; attributions in NOTICE, hashes in
  `sosia/dizionari/FONTI.json`, integrity test in `tests/test_dizionari_060.py`.
- Places: ISTAT names only after "frazione", "località", "nato a", "residente a", "comune di", a CAP or before a province
  code (municipalities also after a plain preposition); municipalities in capitals in headers; British villages only with
  a preposition, a comma or a postcode; roads without a suffix with a house number ("8 Deansgate,") or at the start of an
  address line; house and farm names in an address ("Rose Cottage", "The Old Rectory", "Croft 7", "Ty Gwyn" on its own
  line before the postcode); US counties, townships, reservations; rural routes, PO boxes, county roads and highways (only
  the digits change); Italian country addresses (strada vicinale/comunale/provinciale, cascina, podere, masseria, borgata).
- Dates: quarters without a year ("second quarter", "q1", "3rd quarter", "terzo trimestre"), Italian months in capitals,
  "decreto del 10 maggio 2023" (a court decree) is no longer taken for a law date.

### Fixed
- Place sequences: "Vallo della Lucania" stopped at "Vallo del".
- `norm()` fast path for ASCII strings: startup with the larger lists +0.3 s instead of +0.8 s.

### Measured (final sealed set 5, once, 80 new documents focused on rare places)
- Round trip 80/80, restore after rewrite 99.7%, timeline 89.2%, date leaks 28, dates shifted by mistake 51, codes 97.1%,
  names 96.5%, places 79.5%, precision 92.1%. Same 320 development documents, rules only: places 94.1% → 96.7%, names
  92.8% → 93.1%, precision 95.2% → 94.8%. Latency unchanged (long PDF +435 ms). Real Claude test: 9 calls, about
  0.59 USD, with the shield 16/16 surnames and 20/20 dates.

## [0.5.0] - 2026-10-27

Dates first ("when in doubt, shift"), more names and places, long PDFs faster than 0.2.0, streaming restore guaranteed.

### Added
- Dates: separate measures of leaks (dates left in clear) and dates shifted by mistake. Ambiguous forms are shifted:
  US day/month without a year at the start of a ledger line ("02/03  Direct deposit"), day/month invalid in the document
  convention ("8/29" in a British text), month names after more contexts ("each June", "mid-April", "(July through
  September)", "April charges/arrears"), "from 1 May", relative expressions with units ("a fortnight ago", "two days
  ago", "due settimane fa"), "il 3 del mese scorso", nineteenth-century years with context ("dates to 1887"). Relative
  words become an absolute shifted date only when the document date is known; otherwise they stay relative.
- The shift Δ is never close to a whole number of years, so a day/month without a year never keeps its original form.
- Names: "Dwayne \"Deej\" Hunter" and "Immacolata (Imma) Ruocco" (name, nickname, surname), couples sharing a surname
  ("Kenji and Ruth Nakagawa"), initials before a surname even when it is a word ("G. Rosa, consigliere", "dott. G.
  Righetti"), "known to the staff as", "alias", "chiamata \"Oksi\"", lowercase names after a greeting or a kinship
  word ("ciao marco", "zia carmela") and as chat authors; their lowercase occurrences are replaced and restored.
- Places: Italian streets without "via" after a town or an address cue ("Parma, Bixio 18", "Domicilio fiscale: Madonna
  Pellegrina 40", "dell'Industria 7"), the CAP after them, English streets with "de"/"of"/"y" and "Mall"/"Gate",
  English addresses and UK postcodes inside Italian texts; card numbers with underscores; codes like "PE 2022/0457".
- GLiNER thresholds per label (persons 0.40, places 0.45, organisations and codes 0.55-0.60).
- Optional "leak-proof" mode for medical and legal texts (`fuga_sensibili=True`), off by default (measured cost: +0.2
  points of names, -1.5 points of precision).

### Changed
- Long texts: the round-trip check reads only the blocks the prefilter considers clean; alias alternations are split by
  initial letter; the round-trip diff works line by line. 23,700-character PDF: +435 ms (0.4.0 +1,061 ms, 0.2.0 +743 ms).
  Long sessions with thousands of aliases: about 5 times faster.
- Streaming restore keeps the already emitted text as left context and always holds back a tail as long as the longest
  fake value: identical to the original on 320/320 documents cut at random (0.4.0: 145/320). The visible text arrives
  with a short delay (40-160 characters).
- Fake US/UK towns: when the short list is exhausted, the gazetteer is used (no more repeated aliases in long sessions).

### Measured (final sealed set 4, once, 80 new documents)
- Round trip 80/80, restore after rewrite 99.8%, timeline 88.4%, date leaks 45 (target 0, not met), dates shifted by
  mistake 71, codes 98.6%, names 95.1%, places 84.2% (English 76.9%), precision 91.6%. Real Claude test (9 calls,
  11,775 input and 5,694 output tokens, about 0.60 USD): with the shield 16/16 surnames and 20/20 dates, no invented
  date, no alias left in the summaries.

## [0.4.0] - 2026-10-27

Correctness first: identical round trip guaranteed, one shift for every kind of date, faster first request.

### Added
- Round-trip check on every outgoing text: restore without the model must give the original byte for byte; otherwise
  the piece is sent as a placeholder `⟦Sn⟧` that comes back exactly. Never altered text.
- Dates: partial and relative forms — "ottobre 2026", "07/2025", "Q3 2025", "terzo trimestre", year ranges
  "2019-2021", years with context (built, since, fino al, estate…), ranges "dal 3 al 10 marzo" / "March 3–10, 2025",
  month ranges "marzo-aprile 2025", dates in Italian words, "3 u.s." / "9 corr." / "5 p.v.", "the 14th", "the 3rd of
  last month", "giovedì 8"; the reference month comes from the document date (header or label); law dates (D.Lgs.,
  R.D., Act, Public Law, GDPR "applicabile dal") stay untouched.
- Exact restore of mixed-case surnames ("MACLEOD-Wood" and "MacLeod-Wood"), US state names ("Portland, Oregon"),
  street numbers before the street name, zero padding of dates.
- Italian addresses without "via" in tables ("Bixio 18, interno 4, 43125"), "via dei Mille" / "via dell'Industria",
  CAP after the address or in brackets, more street types (scali, calata, lungarno…); phones "0522 / 296111";
  +44 and +1 numbers inside Italian texts; names: labels mid-line, nicknames ("Gigi (Luigi Valle…)", "il Marchino,"),
  kinship without article ("zia Nella"), attendance lists.
- Common-word lists (Italian ~37,000 forms, English ~10,600) for the prefilter and to reject non-names.
- Sealed final sets: encrypted, hashed, one measurement only.

### Changed
- Long texts are analysed only in the parts the prefilter flags: first request +112 ms (was +286 ms in 0.2.0, +544 ms
  in 0.3.0).
- Corrections by the authors of the first blind set (missing phone numbers, one relative date).

### Measured (final sealed set, once)
- Round trip 80/80, restore after rewrite 99.9%, timeline 89.6%, codes 97.9%, names 95.2%, places 94.0%,
  precision 95.6%. Targets for coverage and timeline not met.

## [0.3.0] - 2026-10-27

English (US and UK), more codes, places and names. The 0.2.0 latency work is now in the main package.

### Added
- Language detection per text (`it`, `en`, `misto`) and US/UK date convention per document; dates keep format,
  language and ordinal suffix ("March 4th", "the 6th day of March"); numeric dates without year ("02/03").
- English detectors and valid surrogates: SSN, ITIN, UK National Insurance number, NHS number (mod 11), ABA routing
  (checksum), sort code, account, passport, driver's licence (incl. UK 16-character), VIN, US/UK plates, US/UK phones
  (fictional ranges), ZIP/ZIP+4, UK postcode, "City, ST", street addresses with the number first.
- English names: titles, roles, labels, "SURNAME, First", attendance lists, sign-offs and greetings, nicknames in quotes or
  brackets, particles (O', Mc, Van der, De La, ap); English alias pools; Italian names in English text keep Italian aliases.
- Italian: cadastral data (foglio, particella, mappale, subalterno, sezione), generic case and ID numbers, CAP after the
  street number, city before "via", frazioni and quartieri, "nato il … a …", kinship cues, "detto/detta", toll-free numbers.
- Dictionaries in `sosia/dizionari` (~6,000 first names, 8,500 surnames, 3,200 Italian comuni, 840 frazioni, 1,900 foreign
  cities, 9,000 US/UK places), used only for recognition.
- Blind benchmark: 80 frozen documents, development/final split, final run locked to once.
- Test with a real model (Claude) on summaries, with and without the shield.

### Changed
- Version 0.2.0 (prefilter, caches, background model, streaming hold-back) merged into the main package.
- No two real values can map to the same fake value of a code type (restore would confuse them).
- Streaming restore also holds back a street number before a street name and phone numbers with brackets.

### Measured (final blind set, once)
- Codes 96.2%, names 97.4%, places 91.8%, precision 90.2%, timeline 91.6%, exact round trip 34/40, restore after rewrite
  100%. Targets (99/98/97/100%) not met.

## [0.2.0] - 2026-10-27

Conversation latency (merged into the main package in 0.3.0).

### Added
- Fast prefilter (< 20 ms): text with nothing potentially personal passes without analysis.
- Per-session memory of results: system prompt, CLI context and already-seen messages are not re-analysed.
- GLiNER "auto" mode: the model runs only on sentences with unknown capitalised words, loaded in
  the background and warmed up; until ready, those words are replaced as a precaution.
- Streaming restore that holds back only the last word when it could become a fake value.

### Changed
- Time to first token through the proxy: from +570–600 ms to +5–9 ms on short messages,
  from +2,417 ms to +26 ms on a ~2,500-character document (CPU, fake provider).
- Blind-set recall unchanged (names 94.3%, places 95.7%, codes 75.4%).

## [0.1.0] - 2026-10-27

First working version.

### Added
- Realistic, consistent surrogates: valid codice fiscale rebuilt from fake name, shifted birth date
  and fake birthplace; valid IBAN (CIN + mod 97) and partita IVA; constant aliases for name variants.
- Session-wide date shift by whole weeks (timeline and weekdays preserved); legal references untouched.
- Local age/deadline computation with `⟦OGGI⟧`, `⟦ETA:…⟧`, `⟦GIORNI:…⟧`, `⟦SCADENZA:…⟧` markers,
  so today's date is not disclosed to the provider.
- Restore, including streaming, rewritten aliases, initials and recomputed dates; uncertain spots reported.
- Anthropic (`/v1/messages`) and OpenAI (`/v1/chat/completions`, `/v1/responses`) compatible local proxy.
- Formats: TXT, MD, CSV, JSON, DOCX, XLSX, PDF (text only), EML.
- Encrypted local map (AES-256-GCM, DPAPI or scrypt) with authenticated expiry.
- Optional local NER with GLiNER (CPU only, offline).
- Benchmark with invented documents and three blind sets.
