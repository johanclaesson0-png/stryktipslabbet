# V42 – kronologisk faktorvalidering

Återanvänder V19:s låsta urvalsregel, senaste verkliga snapshot minst 30 minuter före spelstopp. V40:s källurval kräver exakt källhash och förhandsrapport. Matchfakta måste även passera dess egen validering. Inga moderna ligacacher eller resultat som ännu inte observerats används som träningsunderlag.

Två experimentella varianter: indikatorer (streckrörelse utan motsvarande odds, svag inbördes historik, kombinationen; separata grupper för hemma- och bortafavorit) och motståndarjusterad form (senaste fem registrerade resultat, senaste inom 21 dagar, minst tre motståndare med daterat tidigare PPG, samma ligatillhörighet; poäng plus 0,5 gånger motståndar-PPG minus 1,5; skillnad minst 0,5 klassas som hemma/bortafördel). Inget stöd för att dessa trösklar är optimala. Valda efter 4982.

För varje testomgång tränas endast på tidigare omgångar vars officiella facit observerades strikt före testobservationen. Minst fem träningsomgångar och minst 15 matcher per faktorgrupp. Genomsnittlig residual per utfall krymps med 40 pseudoobservationer och skalas ned till högst 5 procentenheters residual innan positiv normalisering. Okänd eller otillräcklig grupp ger exakt marknadsbaslinje. Inga sökningar efter optimala parametrar.

Mått: parvis Brier, log loss, top1, binära mått för kryss, motståndarseger och bortaskräll mot hemmafavorit; samtliga testmatcher samt de faktiskt justerade. Hypotetiska system jämförs på exakt lika antal rader, inom 1800 kr, med officiell historisk utdelning. Ingen verklig spelrekommendation eller ändring av ordinarie modell. Utvärdering är retrospektiv replay även efter designomgången; V39:s prospektivt sparade indikatorrapporter är en separat evidensserie. Det krävs ytterligare faktiskt arkiverade experimentprognoser och ett större urval innan någon slutsats om generalisering. Om ingen testomgång finns visas null, inte falsk förbättring.

Ingen ny extern källa, inga privata uppgifter eller AI-nycklar.
