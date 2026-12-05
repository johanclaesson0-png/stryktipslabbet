# V36/V37 – obligatorisk innehållsgranskning och reservhistorik

## V36
- V35:s grönmarkering av matchfakta och form kräver nu minst fem dokumenterade matcher per lag och senaste match inom 21 dagar.
- V36 granskar varje lag, daterad ligahistorik, fem/tio matcher, hemma/borta, inbördes möten, tabell, motstånd, expert- och truppunderlag. xG/xGA är uttryckligen ej verifierade. Fullständig matchgranskning är blockerad så länge obligatoriska områden saknas.
- Nya formrapporter markeras med freshness_gate_version. Den experimentella V14-justeringen används endast om båda lagens senaste match är inom 21 dagar och båda har minst fem matcher. Äldre rapporter reproduceras med sina tidigare regler. Marknadsmodellens sannolikheter och budgetar är oförändrade.
- 21 dagar är en konservativ första driftsgräns, inte en validerad statistisk tröskel. Den kan ge legitima varningar vid exempelvis landslagsuppehåll. Fem senaste registrerade matcher innebär inte säker fullständighet.

## V37
- Explicita lagnamnsalias för Hull, Coventry, Norwich, Stoke och Peterborough används även när tidigare cachade ligafiler läses.
- Vid informationsluckor visas separat reservhistorik från det redan publicerade femårsarkivet, efter datum-, resultat- och dubblettkontroller. Kupongdatum är omgångens datum, inte kickoff. Reservposter måste vara minst sju dagar äldre än observationens datum; samma lagpar inom sju dagar undertrycks konservativt och motsägande resultat flaggas. Detta kan också undertrycka verkliga olika matcher.
- Reservhistoriken är inte komplett ligahistorik och ändrar inte formmodellens sannolikheter, tabell eller vilodagar. Inga nya externa API-anrop eller publiceringsrättigheter krävs i denna första etapp.
- Efter spelstopp är V36-rapporten en efterhandsdiagnos, aldrig en fryst förhandsprognos. Äldre rapportfiler och system skrivs inte om.

## Nästa etapp
Komplettera licensierade, aktuella liga-/xG-källor; verifiera lag-ID och exakta matchdatum från officiella källor; frys framtida kvalitetsrapporter före spelstopp; övervaka och larma om luckor. Ingen automatisk modelljustering baserad på reservarkivet förrän separat validering genomförts.

Test: python -m unittest discover -s tests -v
Bygg: python -m scripts.publish


## V37.1 – aktuella alternativa källor
- OpenFootball England original-TXT (CC0) för Premier League och Championship kontrolleras dagligen. Den får ersätta en äldre JSON-fil bara vid fler, nyare och överensstämmande resultat. Samma upstream är inte oberoende bevis. En ny JSON-hämtning får inte försämra täckningen.
- OpenLigaDB kontrolleras för uttryckligen mappade ligor (PL, Bundesliga 1/2, La Liga); daglig central cache, change-marker, inga klientanrop, ingen bilddata. En heltäckande aktuell säsong kan ersätta en äldre liga först efter identitets-, datum-, fullständighets- och överlappskontroll. Inga andra ligor gissas.
- Data: [OpenLigaDB](https://www.openligadb.de), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Den separata normaliserade databasen under data/form/alternatives/openligadb/ och utdrag därifrån är tillgängliga under ODbL 1.0. Övriga källor behåller sina respektive licenser. Upphovsmannens [API-villkor](https://www.openligadb.de/en/terms-of-use) gäller; källdata är communityinmatade och kan vara ofullständiga. Ingen garanti om tillgänglighet.
- Officiell planerad matchstart länkas till reservhistoriken när tidigare validerad kupong, entydig matchposition och officiellt facit överensstämmer och båda observationerna föregår aktuell observation. Detta är inte bevis på verklig avsparkstid eller exakt slutresultat. Äldre arkivposter utan officiellt underlag behåller kupongdatum.
- De nya källorna har en strikt spärr: inga för gamla, ofullständiga eller motstridiga resultat tas automatiskt in som fullständig ligaform. Ordinarie oddsmodell, historiskt frysta prognoser och modellvikter ändras inte. Källtäckning och återstående fel visas på startsidan.
- Championship och andra ligor som saknar verifierad oberoende täckning behåller befintliga källor och varningar. xG, truppdata och experträttigheter är inte lösta av V37.1.
