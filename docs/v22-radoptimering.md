# V22 – radoptimering och datakvalitet

Experimentell jämförelse, inte en ny prognosmodell. Budgettak 1 800 kr och unika rader. M-systemet jämförs med samma antal högst rankade enkelrader och 1 800 högst rankade enkelrader. Prefixbeskärning är exakt under oberoende positiva sannolikheter: varje borttaget prefix kan för varje suffix domineras av minst k behållna prefix med samma suffix. Ingen påstådd förbättring i faktisk avkastning.

Hamming-avståndstransform över 3^13 utfall räknar sannolikheten för minst en rad med 10–13 rätt utan dubbelräkning. Förväntade antal exakta rättklasser finns separat i JSON. Efter spelstopp rättas bara sparade prognoser mot officiellt resultat; ingen retroaktiv skapning. Resultat är hypotetiska, inte faktiska utbetalningar. Inga privata laguppgifter.

Datakvalitet: matchad källsnapshot, formens senaste källmatch per lag, varning över 21 dagar, marknadsrörelse, verifieringsstatus för spelarfrånvaro. En färsk källmatch är inte bevis på fullständigt underlag. Ingen ny justering av odds. Flerbolagsodds, xG och aktuella startelvor återstår; V20:s pottmodell gäller ännu inte godtyckliga radlistor.

Export: tekniskt utkast med produktnamn och E-rader, kommaseparerat. Se https://liverattning.se/vanliga-fragor och https://r-system.se/stryktipset. Rubrikrad och aktuell laggräns måste verifieras i Svenska Spels inloggade tjänst innan användning. Ingen automatisk uppladdning eller inlämning.

Testa: python -m unittest tests.test_v22_rows (eller discover).

## Radval och skrällvikt (låst 2026-12-27, från omgång 4986)

Sidan låter användaren välja 1–1 800 rader, antingen de troligaste eller med skrällvikt: per tecken `p*(p/s)` där `s` är folkets streckandel (golv 0,5 %). V22:s frysta rapport och schema är oförändrade. Skrällraderna härleds ur den frysta rapporten med en låst regel, och `data/v22_value_settlements` jämför dem med lika många troligaste rader (1 728) efter facit. Omgångar före 4986 rättas inte med regeln, eftersom den valdes efter dem.

Historiskt test, 241 omgångar 2022–2026, 1 728 rader (Svenska Spels startodds och slutstreck, officiella utdelningar): 13 rätt i 18 omgångar för troligaste raderna, 11 för M-systemet, 8 för skrällvikten. Återbetalning per krona 2024–2026: 0,50 / 0,51 / 0,75. Skrällviktens intervall är brett (0,30–1,47) och utan de tre bästa omgångarna är siffran 0,33. Inget alternativ är bevisat lönsamt.

## Skrällista (låst 2026-12-27, från omgång 4986)

Lagseger för icke-favorit, marknadsodds 15–36 %, kvot odds/streck 1,1–1,5. Kryss ingår inte. Endast information, inga rader ändras. Historik (Svenska Spels startodds och slutstreck): 769 tecken 2022–juni 2024 slog in i 29,1 % mot 26,6 % enligt oddsen; 671 tecken juli 2024–2026 i 31,9 % mot 26,8 %. Båda perioderna var kända när regeln valdes bland många varianter, så testet är inte oberoende. `data/v22_upset_settlements` följer regeln mot facit framåt.

### Oberoende prov av skrällistan (2026-12-27)

Streck från Stryktipset.org:s sammanställning (Svenska Spels uppgifter) kopplades till marknadens snittodds före match för september 2020–december 2021, en period som inte användes när regeln valdes. 142 tecken uppfyllde regeln; 25,4 % slog in mot 26,9 % enligt oddsen och 21,2 % enligt strecken. Ingen träffördel mot oddsen kunde bekräftas. Osäkerheten är stor (ungefär ±7 procentenheter) och Championship/League One 2020/21 saknas i underlaget. Regeln är oförändrad.

### Större oberoende prov (2027-01-01)

Folkets streck 2013–2021 (Stryktipset.org, uppgifter från Svenska Spel) kopplades till marknadens snittodds före match. 6 402 av 9 180 matcher 2013–2026 kopplades, utan avvikande resultat. Rådata publiceras inte.

| Tecken, 2013–dec 2021 | Antal | Slog in | Odds | Streck |
|---|---:|---:|---:|---:|
| Skrällistan (kvot 1,1–1,5) | 1 722 | 26,9 % | 26,8 % | 21,2 % |
| Kvot 1,5 eller mer | 710 | 22,5 % | 23,3 % | 13,9 % |
| Ej understreckade lagskrällar | 1 084 | 29,4 % | 29,9 % | 31,5 % |
| Understreckade kryss | 1 768 | 22,8 % | 25,2 % | 20,0 % |

Ingen träffördel mot oddsen bekräftades. Mönstren för lag med tur (mål mot skott på mål) krympte på orörda säsonger till ungefär 1–2 procentenheter och försvann i England 1–3 mot Pinnacles slutodds. En korrigering av oddsen för favoritbias (exponent 1,077 skattad på England 2005–2020) förbättrade stora ligadata marginellt men inte Svenska Spels odds eller antalet rätt på 241 omgångar. Inga regler eller vikter är ändrade.
