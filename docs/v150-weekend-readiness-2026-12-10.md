# Driftberedskap 2026-12-10 – omgång 4983

## Verifierat
- Actions 48529222014: 345 tester, sparad observation 10:50:55 UTC, lyckad Pages-publicering och V114 HTTP-kvittens för V112/V122.
- Heartbeat 48515834098 och 48403037941: misslyckade kontroller. Den första loggen visar för gammal observation och bygge. Schemaläggning är inte bevis för körning.
- V34: nyckel konfigurerad men publiceringsgodkännande saknas. V35.1 hoppades över. Behåll dessa spärrar; inga nya rättigheter eller hemligheter.
- Topptipset 4487–4489: detalj-API HTTP 500. Kontrollera fixture-only kontra fullständiga odds separat; inga fabricerade odds.
- 6 lagrade observationer av 4983, 12/13 komplett lagform, inga verifierade spelarrapporter.

## Kandidat
V150 samlar befintliga bevis. Föreslagen ändring av minimalt insamlingsintervall för befintligt Stryktipset-API: 60 minuter utanför sista dygnet, 30 minuter inom sista dygnet (befintligt cron oförändrat, maximalt två ordinarie hämtningar per timme). Det ger marginal mot V41:s befintliga kvalitetsgränser. Kontrollera leverantörens villkor och belastning före aktivering; sänk aldrig kvalitetsgränser för att dölja föråldrade data. Ingen automatisk spelinlämning, modelländring, arkivomskrivning eller ny kostnad avsedd.

## Grindar inför merge och drift
1. Full CI på exakt kandidat, kontrollera mergebarhet och bevara alla main-data.
2. Verifiera faktiska Actions-körningar och V106/V112 per källa, inte bara gröna jobb; undersök schemaluckor separat.
3. V114/V150 kontroll av exakta publicerade rapporter och filhashar. Ingen grönmarkering vid gamla eller okända uppgifter.
4. Verifiera V73/V103 arkivkvittens före spelstopp 2026-12-12 14:59 UTC. Förhandsbevis får inte skapas retroaktivt.
5. Kontrollera xG, lagidentitet och Championship mot V122. Markera saknade/skadade källor som okända. Inga nya källor utan dokumenterade rättigheter.
