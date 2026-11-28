# V36 – validering före modelländring

Beslut 28 november 2026, efter omgång 4981. Ingen modell eller insats ändras baserat på ett enskilt resultat. Ordinarie oddsmodell förblir referens. V19:s befintliga evidenskrav gäller: minst 30 oberoende omgångar, 300 jämförbara matcher, Brier-förbättring minst 0,004, positiv loglossförbättring och positiv kronologisk holdout; ingen automatisk aktivering.

## Baslinje från repo

V19:s senaste rapport (2026-11-28 18:29 UTC) har 2 frysta omgångar med verifierat facit. Form: 1 omgång, 10 matcher, Brier 0,581117 (odds) mot 0,583453 (form). Spelarfrånvaro: 0 jämförbara matcher. Streckvärde: två systemjämförelser, ingen validerad sannolikhetsmodell. V31 har 909 retrospektiva observationer från 8 kuponger och 89 matchpositioner; 188 identiteter, varav 97 mänskliga. Observationerna är inte 909 oberoende matcher.

## Explorativ kontroll (inte förhandsvalidering)

På de två omgångarna 4979 och 4980 med sparade odds och officiella resultat matchades arkiverade mänskliga 1/X/2-tips mot exakt lag, matchnummer och omgång, verifierad kupongstatus och samma utfall. Källtiden ska föregå oddsavläsningen och spelstopp. Motstridiga tips per identitet utesluts; en röst per publicistgrupp (genomsnitt inom grupp). Minst två grupper per match. Fast 5 % blandning, ingen efterhandsanpassning. Avläsningen av expertarkivet skedde efter omgångarna och kan ha överlevnads- eller revisionsbias; testet ska aldrig räknas mot V19:s evidenskrav.

- Jämförbara matcher: 21.
- Brier (lägre bättre): odds 0.537904, expert 0.526302.
- Log loss (lägre bättre): odds 0.915478, expert 0.898402.
- Två omgångar är otillräckligt för slutsats eller viktändring.

## Riskredovisning

Inför spelstopp beräknar exakt Poisson-binomialfördelning av högsta antal rätt per fullständigt M-system, under antagande om oberoende matchutfall. Visar 13, minst 12/11/10, högst 9 rätt, både enligt odds och expertmodell. Högst 9 är undre gräns för nollutdelning; utfall i vinstgrupper utan utdelning kan också ge noll. Visar svagaste enkeltecken efter oddsbaserad täckningschans, inte en rekommendation att öka radbudgeten.

## Nästa kontroller (inte genomförda)

1. Arkivera varje publicerad samlad analys med exakt snapshot-ID och källtider före spelstopp; ändra aldrig historiska rapporter.
2. Jämför expertgrupper med odds på samma matcher; vikter förregistreras och prövas i senare kronologisk holdout. Ingen automatisk ändring.
3. Utvärdera xG och spelardata bara med före-spelstopp-tidsstämplade källor och kända datarättigheter. Saknad täckning redovisas.
4. Jämför M-system och redan befintliga V22-radlistor under lika kostnad; redovisa faktiska historiska utbetalningar, träfftäckning och nollutdelning. Ingen efterhandsoptimering eller påstående om framtida lönsamhet.
5. Omgång 4981 får inte läggas in som officiellt rättad innan Svenska Spels resultat finns i data/results/4981.json. Tidigare chattuppgift om facit är inte ett verifierat reporesultat.
