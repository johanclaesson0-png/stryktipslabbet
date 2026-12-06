# V113–V122 · Källkvalitet och drift
Datum: 2026-12-06. Forskningsrapport; inga förändringar i modell, insats, dataleverantör eller rättighetsgrind.

- V113: matchar giltiga lokalt arkiverade observationer mot insamlarens verkliga start- och sluttid. Frånvarande kvittens ger okänt; tidsmässig överensstämmelse är inte bevis för exakt skrivning eller fullständig insamling.
- V114: separat jobb efter Pages-deploy hämtar V112 och V122 via HTTPS och kräver exakt körnings-ID och försök. Begränsade återförsök; kvittens som Actions-artefakt (90 dagar). Grönt deployjobb ensamt är inte HTTP-bevis. Kontroll efter publicering kan inte fastställa förhandstillgänglighet före spelstopp.
- V115: exakta normaliserade namn i kompletta aktuella scheman för Premier League/Championship. Flera möjliga ligor ger konflikt, okänt namn förblir okänt. Ingen fuzzy-matchning eller verifiering av officiellt klubb-ID.
- V116: kontrollerar 24 lag, 552 riktade hemma/borta-par, dubbletter och ogiltiga rader, samt schemats aktualitet. Komplett struktur är inte en garanti för korrekta datum eller resultat.
- V117: jämför exakta datum och hemma/bortalag mellan registrerade resultatkällor. Schema och primär OpenFootball räknas som samma källfamilj. Överensstämmelse innebär inte oberoende. Uppskjutna matcher kan sakna resultat; inga resultat skrivs över.
- V118: skiljer senaste xG-matchdatum från hämttid. Mer än 21 dagar sedan senaste registrerade match eller mer än tre dagar sedan cachehämtning markeras gammalt. Publiceringstid och förhandstillgänglighet är inte verifierade.
- V119: positiva cupobservationer under 7/14 dagar. Inte komplett belastning eller faktiskt antal vilodagar. Inget nytt cupunderlag hämtas.
- V120: använder endast truppunderlag med samma omgång, observation, stängningstid och snapshot-hash samt aktuell rapport före stopp. Konflikt, bekräftad/listad/okänd elva och antal frånvarorapporter skiljs åt. Ingen rapport betyder inte att laget är skadefritt.
- V121: rapporten använder explicita okänt-, konflikt-, gammalt- och observerat/ej oberoende verifierat-tillstånd. Ingen sammanvägd kvalitetsprocent; befintliga prognosgrindar ändras inte.
- V122: samlad rapport i laboratoriet med matchvis kontroll. Stängda omgångar och gamla rapporter visas inte som aktuella förhandsbevis.

Tester: komplett kontra duplicerat schema, källkonflikt, tvetydig lagidentitet, xG-tidsgränser, okänd insamlingskvittens, exakt deployidentitet och snapshotkoppling. Browser smoke-test omfattar även den nya panelen. Syntetiska testfall etablerar inte faktisk källtäckning. Inga nya API-nycklar, kostnader eller publiceringsrättigheter.
