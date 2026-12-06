# V61–V63 – separata utfalls- och likakostnadsexperiment

V61 beräknar ligans observerade kryssandel och respektive lags hemma-/bortakryssandel i aktuell säsong. Minst 95 % ligatäckning, åtta matcher per lag (V59), minst 40 ligamatcher och fem fullständiga konfliktfria matcher per relevant spelplats. Varje andel krymps med tio pseudoobservationer mot ligans kryssandel. Medelvärdet blandas med marknaden med 15 % vikt och högst 2,5 procentenheters kryssändring; resterande sannolikhet fördelas proportionellt. Inte en optimerad modell.

V62 håller krysssannolikheten exakt konstant och använder V59:s Elo-förväntade poäng minus halva marknadens krysssannolikhet som ett experimentellt riktvärde för hemmaseger. Om båda lagens motståndarjusterade form finns används 0,10 gånger residualskillnaden. 15 % blandning mot marknad, max tre procentenheter förskjutning mellan hemmaseger och bortaseger. Saknad kvalificerad data betyder oförändrad baslinje. Parametrar valda före nästa kupong men efter 4982, ingen validerad effekt.

V63 kombinerar de två justeringarna med max tre procentenheter per utfall och positiv sannolikhetsgrind. Optimerar hypotetiska matematiska system under befintliga budgettak 100 och 1800 kr med exakt samma radantal som respektive oddsbaslinje. Detta maximerar täckningssannolikheten under antagande om oberoende matcher, inte förväntad ekonomisk avkastning. Samma sannolikheter ger samma system. Ingen faktisk insats, köp eller automatisk modellaktivering.

Frys första giltiga körning 30–120 min före officiellt spelstopp, observation högst 60 min gammal, endast omgångar efter 4982. Använd V58/V59:s researchdata som faktiskt fanns före oddsobservation, exakt lagpar och matchdatum, källproveniens, hash på ingående resultat och rapportchecksumma. Hash är inte oberoende bevis på publiceringstid. Rätta enbart återläst arkiv med matchande snapshot och verifierat officiellt facit. Mät Brier/log loss/top1, kryss, hemma- och bortaskräll (seger för motsatt sida när marknadsfavoriten är ett segertecken), justerade matcher separat, deskriptivt bootstrapintervall per omgång, lika faktisk hypotetisk kostnad och officiell utdelning. Ingen historisk frysning i efterhand. V51 och V44 hålls separata. Inga ordinarie tipsvikter ändras.

Test: python -m unittest discover -s tests -v
Bygg: python -m scripts.publish
