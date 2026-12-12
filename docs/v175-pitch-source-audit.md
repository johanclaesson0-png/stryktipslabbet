# V175 – verifieringsspår för PitchAPI (ingen produktionsaktivering)

Leverantörens offentliga dokumentation, kontrollerad 12 december 2026:
- https://pitchapi.dev/leagues – Premier League, Championship, League One, League Two finns angivna.
- https://pitchapi.dev/docs – gratisnyckel, nuvarande och föregående säsong, 15 000 anrop/dag enligt leverantören.
- https://pitchapi.dev/terms – leverantören medger egen återanvändning; tredjepartsrättigheter är inte garanterade.
- https://pitchapi.dev/openapi.json – form/fixture, shots (expected_goals), lineups (confirmed true/false). Ingen skada/avstängning i kontraktet.

Nyckel krävs för autentiserad dataverifiering. Ingen nyckel finns konfigurerad för detta test. Ingen produktionskälla ändras. Ingen registrering eller kostnad har gjorts. För privat granskningskörning krävs uttryckligt tillåten användning, PITCHAPI_RESEARCH_APPROVED=1 och PITCHAPI_KEY som miljöhemlighet; kör python -m scripts.v175_pitch_probe. Lagra aldrig nyckel i repo/chat/webbläsare. Rapporten innehåller endast räknare, inga råsvar, spelarnamn, provider-ID eller modellpåverkan. Max 160 läsande anrop per engångskörning; strikt kupong/kickoff, fem aktuella resultat, giltiga positiva skott-xG-observationer för båda sidor, särredovisning av bekräftad/predicerad startelva. Observerad skottdata bevisar inte fullständig skottinsamling. En stale kupong stoppar testet. Kör inte efter spelstopp. Ingen automatisk körning aktiverad.

Expertunderlag: aktuella källsidor finns (Oddscentralen, Speltjänst, Bettingkollen), men inga automatiskt verifierade förhandsval eller publiceringsrättigheter styrkta. Inga kopierade tipstabeller. Befintlig manuell intake skiljs från automatisering.
