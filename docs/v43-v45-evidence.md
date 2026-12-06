# V43–V45: evidens, arkiv och prospektiva tester

## V43 – inventering
Hela befintliga femårsarkivet, verifierade facit och snapshot-mappar kartläggs. För varje omgång redovisas resultatarkiv, faktiskt lagrade odds och streck (V19:s urval minst 30 min före stopp), verifierat facit med matchande snapshot, matchfakta och rörelser med identisk observation/källhash. Matchfakta måste passera sin egen validering. Ligatäckning är senaste registrerade tävling per lagobservation, inte en officiell klassning av kupongens tävling. Färsk form kräver minst fem registrerade resultat och senaste inom 21 dagar. Motståndarjusterad form kräver V42:s ytterligare kontroller. xG saknar integrerad, verifierad källa. Inga nya externa historiska odds eller xG importerade; inventeringen identifierar behovet, inte löser det.

## V44 – verkliga förhandsprognoser
Första framgångsrika ordinarie körningen 30–120 min före officiellt spelstopp med observation högst 60 min gammal. Gäller endast omgångar efter 4982. Träningsdata begränsas till tidigare omgångars verifierade facit som observerats före aktuell oddsobservation, med V42:s fasta parametrar. Minst fem tidigare omgångar/15 observationer per grupp för justering, annars exakt baslinje. Sparar samtliga 13 sannolikhetsvektorer, kategorier, vikter och träningsfingeravtryck under data/v44/archive/<draw>.json. Kontrollsumma över rapport, exakt snapshot-hash och tidsgrind. Första sparade rapporten skrivs inte över. Ingen efterhandsfrysning. CLI kontrollerar även faktisk sluttid; arkivet blir synligt vid efterföljande byggning. Vid missat tidsfönster lämnas arkivet tomt. GitHub-commit kan misslyckas; lokal tidsstämpel och hash är inte oberoende bevis på när en fil blev offentlig. Ingen automatisk spelåtgärd.

## V45 – rätta enbart fryst prognos
Rättar enbart V44-arkiv som matchar faktisk lagrad snapshot, kontrollerar sannolikheterna mot frysta vikter, använder validerat officiellt facit och utdelning. Rapporterar avvisade och väntande arkiv separat. Brier, log loss, top1 och binära utfallsmått; separat faktiskt justerade matcher och samtliga matcher. Exakt lika hypotetisk systemkostnad; identiska sannolikheter ger samma system. Deskriptivt draw-block bootstrapintervall vid minst fem omgångar. Även vid 30 justerade omgångar och 300 justerade matcher krävs manuell evidensgranskning. Ingen automatiserad aktivering, inga förändringar i ordinarie oddsmodell. Retrospektiv V42 hålls separat. V44-prognoser är experiment, inte rekommendationer.

Inga nya API-nycklar, privata filer eller ändringar av rättighetsspärrar. Championship och verifierad xG-historik återstår. Förhandsfrysningen går i befintligt halvtimmesflöde, beroende av GitHub-kö och källtillgång.

Test: python -m unittest discover -s tests -v
Bygg: python -m scripts.publish
