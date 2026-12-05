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
