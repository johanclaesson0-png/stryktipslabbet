# Övertagande och första analys – 17 december 2026

Utgångsläge: main `ce9c7b0`. Allt nedan är utforskande. Inga modellvikter,
produktionsflöden eller publicerade sidor har ändrats.

## Datatäckning för omgång 4984 (observation 17/12 19.59 UTC)

| Lager | Verifierat | Kommentar |
| --- | --- | --- |
| Odds och streck | 13/13 | 7 observationer sedan 15/12 |
| Ordinarie lagform | 0/13 matcher | OpenFootball slutar 19/9–11/10 för engelska lag |
| Forskningsform, Elvidge nivå 1–4 | 13/13 (26/26 lag) | Lokal körning, endast ligamatcher, inte i produktion |
| Mänskliga experter | 0/2600 | 67 registrerade kandidater |
| xG, frånvaro, startelvor, rotation | saknas | Okänt, inte noll |
| Cupbelastning | UCL/UEL/UECL ok | FA Cup och EFL Cup: `not_uniquely_listed` |

Varför formen är för gammal: OpenFootballs 2026-27-filer har tappat resultat
jämfört med vår cache (en.1 45 mot 60, en.2 88 mot 95). Spärren avvisar dem
korrekt. Källan går inte att laga härifrån.

Elvidges sammanställning (CC BY 4.0 för sammanställningen) hämtas redan av V55.
Att använda den i ordinarie form kräver ägarens beslut om publicering, eftersom
tredjepartsrättigheter för de underliggande uppgifterna inte är fastställda.

## Fel som rättats på grenen

`Tottenham` kopplades inte till `tottenham hotspur`, så laget saknade all
historik i ordinarie form. Samma sak för `Bristol C` och `Queens PR` i
femårsarkivet.

## Omgång 4979–4983 (65 matcher, `scripts/p2_round_review.py`)

| Mått | Utfall | Förväntat enligt odds |
| --- | ---: | ---: |
| Favoritvinster | 35 | 33,1 |
| Kryss | 18 | 16,2 |
| Favoriter överstreckade ≥10 enheter | 11 av 18 | 9,4 |

Brier: odds 0,601, folkstreck 0,604. Skillnaden 0,002 har 95-procentsintervall
−0,030 till 0,036. Underlaget kan alltså inte skilja dem åt.

## Lagstyrketest (`scripts/p2_strength_backtest.py`)

22 978 engelska ligamatcher, 2015/16 till 15/12 2026, träning endast på tidigare
säsonger. Elo mot basfrekvens: Brier 0,6239 mot 0,6513. Tillägg av form,
hemma-/bortaform, vila, målmiljö eller inbördes möten ändrar Brier med mindre
än 0,0002 och förbättrar inte säkert. Elo bygger redan på resultaten, och testet
säger inget om mot oddsmarknaden.

Kryssandel 2015/16–: Premier League 23,9 %, nivå 2–4 25,9–26,9 %.
2026/27 hittills 29,4 % (847 matcher). Modellens kryssannolikhet ligger mest
mellan 25 och 29 % och skiljer därför dåligt mellan enskilda matcher.

2 292 av 2 465 engelska matcher i femårsarkivet kunde kopplas till division.
I nivå 3 (n=236) och 4 (n=88) vann Elo-favoriten mer sällan än beräknat
(40 mot 45 %, 36 mot 44 %). Litet urval; en hypotes, inte en regel.

## Hypoteser att följa framåt

1. H1: Resultatbaserad form tillför inget utöver odds. Testa på frysta omgångar.
2. H2: Folkstreck är inte sämre kalibrerade än att odds bör behållas ensamma
   som baslinje; följ Brier-skillnaden per omgång.
3. H3: Favoriter i League One/Two på Stryktipset är svagare än lagstyrkan anger.

## Matchfingeravtryck (`scripts/p1_fingerprint.py`)

Ett förhandsblad (`*.pre.json`) och ett separat facitblad (`*.post.json`).
Lager skapade efter spelstopp avvisas. Okända variabler är `null`.
Former enligt ordinarie flöde, båda lagen aktuella: 4979 11, 4980 10, 4981 10,
4982 8, 4983 4, 4984 0 av 13.

## Drift

Schemat ska köra två gånger i timmen men GitHub kör det betydligt glesare.
Frysta analyser har därför legat upp till flera timmar före spelstopp
(4980: cirka 6,7 timmar; 4983: cirka 3,5 timmar).

## Inte verifierat

Den publicerade webbplatsen och Svenska Spels API gick inte att nå från denna
miljö. Privata kupongbilder och expertfiler har inte lästs.

## Beslut 17 december kl. 21.38: Elvidge-data i publicerad lagform

Projektägaren godkände publicering. `scripts/form_elvidge.py` ersätter de
engelska 2026-27-ligorna i lagformen, inklusive League One och Two, när källan
är högst tre dagar gammal och innehåller varje tidigare känd match med samma
datum och resultat. Annars behålls den ordinarie källan för ligan.
Källangivelse finns på sidorna som visar form. Detta ändrar V168:s tidigare
regel att inte spara League One/Two-rader i repositoryt.

Följd: den förregistrerade formmodellen (V14, vikt 0,25) får underlag igen.
Vid torrkörningen ändrades sannolikheter med högst 4,6 procentenheter och två
matchval i vardera experimentsystemet. Oddsbaslinjen och de tre ordinarie
systemen är oförändrade. Cupmatcher ingår inte i formen.
