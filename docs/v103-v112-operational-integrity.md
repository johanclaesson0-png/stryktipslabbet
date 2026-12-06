# V103–V112 · Driftintegritet (2026-12-06)

V103: V98-arkivet och den matchande marknadssnapshoten återläses från en faktiskt hämtad main-commit efter push. Exakta byte och SHA256, körnings-ID och kontrolltid. Endast återläsning före stopp betecknas som verifierad före stopp. Ingen kryptografisk extern tidsstämpling. V104: V99 kopierar de frysta laguppgifterna utan uppdatering. V105: validerar de två lagens identitet, status och booleska/okända värden i arkivet; gamla filer skrivs inte om.

V106: tre separata insamlingskvittenser med start/sluttid, körnings-ID, försök, fasta tillstånd och begränsade räknare. Stryktipset skiljer hämtfel, avvisad data, identifierad frånvaro av öppen kupong, avsiktlig paus och sparad observation. Topptips/Europa skiljer delvis odds, avvisade och blandade resultat. Felmeddelanden/nycklar kopieras inte till kvittenser. Frånvarande kvittens är okänt; en lyckad Actions-körning bevisar inte alla källors framgång. Insamlaren för Stryktipset räknar sparade facit men ännu inte alla avvisade facit.

V107: V88 räknar giltiga observationer med ofullständiga odds separat från kompletta odds och ogiltiga filer. Komplett-odds-fönster redovisas också. Ingen ny systemanalys vid saknade odds. V108: faktiskt planerat insamlingsintervall (360/120/60/30 min) visas separat från 120/60 min kvalitetsgräns. Ingen kvalitetsgrind lättas upp.

V109: klockinventering av fyra viktiga cachefiler. Källans registrerade hämtningstid är inte publiceringstid, och äldre cachefiler kan ha starttid. Ingen retroaktiv korrigering. V110: källregister V92 länkas via inventeringen; inga nya tillstånd påstås. V111: filantal i valda rå-, resultat-, forsknings- och spelarkällors lagringsvägar. Det är en begränsad inventering av offentligt repository, inte en komplett rättighets- eller hemlighetsskanning. Granskning av uppströmsrättigheter och eventuell ändring av repositoryts synlighet återstår; inga filer tas bort och inga källbehörigheter ändras.

V112: operativ panel, faktisk per-run information och V103/V112 som separata Actions-artefakter (90 dagars retention). Lokal byggning utan körningsbevis visar okänt. Artefaktuppladdning efter kontroll är inte garanti att den slutfördes före stopp. Första verkliga förhandskvittensen och produktionskontroll återstår.

Regressionsprov: exakta byte, före/efter cutoff, oförändrade laguppgifter, delvis odds, planerad paus kontra kvalitetsgräns, körnings-ID/försök. Inga ändrade prognosvikter, insatsgränser, tidigare arkiv, källavtal eller nya kostnader.
