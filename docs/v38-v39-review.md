# V38/V39 – granskningsroller och experimentell skrällradar

V38.0 har nio separata regelbaserade perspektiv: datagranskare, marknad, statistik, historik, fotboll, expert, skräll, kritiker och sammanställning. Det är inte nio oberoende AI-modeller; de delar data. Inga LLM-anrop eller nya kostnader. Nästa steg är verkliga separata modellgranskningar med godkänd leverantör, budget och verifierad åtkomst. Granskarnas observationer är källmärkta; data som saknas eller är gamla ska förbli okända.

V39.0 är en förregistrerad uppsättning beskrivande indikatorer: minst 40 % marknadsrisk för utebliven lagfavoritseger (favorit minst 50 %), minst 5 pp överstreckning, minst 15 pp skillnad i favoritens streck- och marknadsrörelse, minst tre kryss i fem färska registrerade matcher, fyra inbördes möten utan favoritseger. Gränserna är designval efter omgång 4982, inte validerade koefficienter. Information som saknas redovisas separat från riskflaggor. Källhash, omgång, lag, observations- och skapandetid måste stämma. Äldre data får inte påverka färsk form; marknadens sannolikheter och alla system förblir oförändrade.

Automatisk körning sparar första verifierade förhandsrapporten per omgång före stopp. Efter spelstopp visas en separat efterhandsdiagnos; den får inte läggas till förhandsarkivet. Utvärdering använder endast dessa arkiverade rapporter och redan verifierade officiella resultat, visar antal flaggade matcher, fel, kryss och summerad marknadsförväntan. Ingen efterhandsanpassning eller påstådd prognosförbättring; antal omgångar är initialt noll.

Championship: OpenLigaDB:s säsongskatalog kontrolleras för en entydigt namngiven engelsk Championship. Ingen gissad shortcut; samma 24 lag/552 matcher och fullständighets-, aktualitets- och överlappskontroll som andra ligor. Om källan inte finns eller inte godkänns behålls varningen. Football-data.org ELC är en alternativ kandidat med gratisnivå och krav på registrering och rättighetskontroll; ingen automatisk aktivering eller nyckelhantering ingår här.

Test: python -m unittest discover -s tests -v
Bygg: python -m scripts.publish
