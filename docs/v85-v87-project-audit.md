# V85–V87 – projektrevision och mobilrättning

## V85 – vad finns och vad vet vi?

- Rättat rapporterat iPhone-fel: båda metadataelementen hade grid-column:2 i mobilläget, så rubriken auto-placerades i nummerkolumnen (22 px). Nu namngivna gridytor för nummer, titel och status. Status under titel på mobil. Inga bokstavsvisa radbrytningar på normala lagnamn. Den tidigare kontrollen av dokumentets scrollbredd var otillräcklig.
- Webbläsartestet kontrollerar alla 13 rubrikers faktiska bredd (minst 65 % av rubrikytan på mobil), radantal (max fyra rader), nummerposition och status under rubrik. Chromium 320/390/1280 och WebKit 390. Inte fysisk iPhone-test.
- Automatiserad inventering av rapportfamiljerna i V35–V84, antal giltigt läsbara rapporter, publicerad datatäckning, V43:s distinkta utfalls- och oddsarkiv, V66:s faktiska modellkohorter. Före V35 finns äldre verktyg och primärdata; inventeringen ersätter inte en radvis genomgång av dem.
- Produktionsbas: odds, befintliga modeller och budgetar. V44/V51/V63: åtta experimentvarianter, V42 retrospektiva varianter. V40/V64–V72 historiska analyser är inte nya förhandsprognoser. V73–V84 operativa vyer och datakvalitet, inte kalibrerade prognoser.
- Källor: Svenska Spel officiella observationer/facit, OpenFootball CC0 (kan vara föråldrat), OpenLigaDB ODbL (täckning och korrigeringar), Sean Elvidges sammanställning deklarerad CC BY (inte garanti för tredjepartsrättigheter), XG Mind deklarerad CC BY (xG-metod och ursprung ej oberoende verifierade), TipsAudit deklarerad CC BY (selektiv historik, inte kupongobservationer), licensgrindade API-Football/ForecastRecord. Ingen ny aktivering.

## V86 – överlapp och svagheter

Sex publiceringsmoduler räknade samma aktuella ligaunderlag separat. En gemensam beräkning per publish-anrop delas nu mellan V51/V52/V57/V58/V63/V64, utan global cache eller förändrade datagrindar. Frysningar och historiska cutoff-beräkningar använder sina egna underlag. Tom cache är också ett giltigt delat resultat. Regressionstest jämför identiska rapporter med tomt underlag. Besparing i antal anrop, inte uppmätt körtid. Kvarvarande överlapp: V40/V64/V67/V70 gör delvis samma historiska genomgång; mät först innan ytterligare sammanslagning. V81 och V82 svarar på olika tidsfrågor och behålls.

Äldre källhämtare, exempelvis V46/V48, använder starttid för hämtning i stället för avslutstid. Detta är en möjlig svaghet nära en observationsgräns; historiska filer ändras inte. Kontrollera även att offentlig GitHub-repo (inte endast Pages) följer källornas rättigheter. Den här revisionen är en arkitektur- och evidensgenomgång, inte fullständig säkerhets-, licens- eller radvis kodrevision.

## V87 – prioritetsplan

P0: verifiera en ny verklig omgång med V73:s fjärrkvittenser för alla tre familjer. Undersök faktiska observationsluckor kontra cron och provider; schema är inte körbevis. P1: hämtningarnas sluttid och källproveniens, rättighetsöversyn, xG/cup/spelartäckning. P2: gemensamma testkohorter och faktiskt justerade matcher, mät mer dubbelt arbete. Avstå nya prognosvarianter tills verkliga förhandsarkiv och facit kan utvärderas. Inga ändrade system, vikter, budgetar eller befintliga arkiv. Rapporten finns i laboratoriet.
