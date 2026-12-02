BD
SET_METRIC
C
BEGIN_EINRICHTEPLAN_INFO
C
ZA,MM,35
MM,AT,1,  10,1,1,,'Maschine'                          ,,'',T
MM,AT,1,  20,1,1,,'Typ'                               ,,'',Z
MM,AT,1,  30,1,1,,'Steuerung'                         ,,'',T
MM,AT,1,  40,1,1,,'Variante'                          ,,'',Z
MM,AT,1,  50,1,1,,'Firma'                             ,,'',T
MM,AT,1,  60,1,1,,'Programmnummer'                    ,,'',T
MM,AT,1,  70,1,1,,'Bearbeiter'                        ,,'',T
MM,AT,1,  80,1,1,,'Datum'                             ,,'',T
MM,AT,1,  90,1,1,,'Auftragsname'                      ,,'',T
MM,AT,1, 100,1,1,,'Anzahl der Programmdurchlaeufe'    ,,'',Z
MM,AT,1, 110,1,1,,'Tafelname'                         ,,'',T
MM,AT,1, 120,1,1,,'Speicherbedarf'                    ,,'',Z
MM,AT,1, 130,1,1,,'Material-ID'                       ,,'',T
MM,AT,1, 140,1,1,,'Tafelgewicht'                      ,,'kg',Z
MM,AT,1, 150,1,1,,'Maschinenzeit'                     ,,'min',Z
MM,AT,1, 160,1,1,,'Bemerkung'                         ,,'',T
MM,AT,1, 170,1,1,,'Flag Automatisiert'                ,,'Bool',Z
MM,AT,1, 180,1,1,,'Flag ToPsxxx-Programm'             ,,'Bool',Z
MM,AT,1, 190,1,1,,'Einrichteplanfilename'             ,,'',T
MM,AT,1, 200,1,1,,'Lagergutbezeichnung'               ,,'',T
MM,AT,1, 210,1,1,,'Palettierungsflag'                 ,,'Bool',Z
MM,AT,1, 220,1,1,,'Palettierungmodus'                 ,,'',Z
MM,AT,1, 230,1,1,,'Palette putzen'                    ,,'Bool',Z
MM,AT,1, 240,1,1,,'Sauger putzen'                     ,,'Bool',Z
MM,AT,1, 250,1,1,,'SystemPalletType'                  ,,'',T
MM,AT,1, 260,1,1,,'Bearbeitungszeit PierceLine'       ,,'min',Z
MM,AT,1, 270,1,1,,'Schneidlänge'                      ,,'mm',Z
MM,AT,1, 280,1,1,,'viewer name machine'               ,,'',T
MM,AT,1, 350,1,1,,'ProgrammingSystemSignature'        ,,'',T
MM,AT,1, 360,1,1,,'PlatformType'                      ,,'',T
MM,AT,1, 370,1,1,,'PowerClass'                        ,,'',T
MM,AT,1, 380,1,1,,'SoftwareVersion'                   ,,'',T
MM,AT,1, 390,1,1,,'WorkingRangeX'                     ,,'mm',Z
MM,AT,1, 400,1,1,,'WorkingRangeY'                     ,,'mm',Z
MM,AT,1, 410,1,1,,'EquipmentNumber'                   ,,'',T
C
ZA,DA,1
DA,'L66',51,'Sin 840D',1,'Trumpf','{{PROGNAME}}','User','{{DATE}}','',{{REPEATS}},
* '{{PROGNAME}}.LST',{{MEMORY}},'{{MATERIAL}}',{{SHEET_WEIGHT}},{{TIME_MIN}},'',0,1,'',
* '{{SHEET_CODE}}',0,1,1,1,'',{{TIME_MIN}},{{CUT_LEN_TOTAL}},'TruLaser 3060 (L66)',
* 'Cut V21.03.55 B00 17.0.0.0','L66','3000','17.0.0_B0',6000,2500,'A0261_0'
C
ENDE_EINRICHTEPLAN_INFO
C
BEGIN_ANALYTICS_DATA
C
ZA,MM,2
MM,AT,1,  10,1,1,,'AnalyticsKey'                      ,,'',T
MM,AT,1,  20,1,1,,'AnalyticsValue'                    ,,'',T
C
ZA,DA,4
DA,'analyticsDataProvider','TruTops Boost Cut'
DA,'FabJobGuid','{{GUID_JOB}}'
DA,'BoostCutJobSessionGuid','{{GUID_SESSION}}'
DA,'NcProgramGuid','{{GUID_NC}}'
C
ENDE_ANALYTICS_DATA
C
BEGIN_PROGRAM_PROPERTIES
C
ZA,MM,6
MM,AT,1,  20,1,1,,'ProgramType'                       ,,'',Z
MM,AT,1,  80,1,1,,'FluidSprayMode'                    ,,'',Z
MM,AT,1, 120,1,1,,'MarkingLaserTechnologyName'        ,,'',T
MM,AT,1, 130,1,1,,'LabelEncodingTypes'                ,,'',Z
MM,AT,1, 140,1,1,,'CodeSignature'                     ,,'',T
MM,AT,1, 160,1,1,,'LabelBeforeCutActive'              ,,'Bool',Z
C
ZA,DA,1
DA,3,0,'ST050MD0-N2S0-30-2',0,'CodeSignature_NONE',0
C
ENDE_PROGRAM_PROPERTIES
C
BEGIN_SHEET_TECH
C
ZA,MM,16
MM,AT,1,  10,1,1,,'Tabellenidentifikator'             ,,'',T
MM,AT,1,  20,1,1,,'Blechmass X'                       ,,'mm',Z
MM,AT,1,  30,1,1,,'Blechmass Y'                       ,,'mm',Z
MM,AT,1,  40,1,1,,'Blechmass Z'                       ,,'mm',Z
MM,AT,1, 200,1,1,,'TRUMPF-Kennung'                    ,,'',Z
MM,AT,1, 220,1,1,,'Blechmass X real'                  ,,'mm',Z
MM,AT,1, 230,1,1,,'Blechmass Y real'                  ,,'mm',Z
MM,AT,1, 240,1,1,,'Materialkennung'                   ,,'',T
MM,AT,1, 260,1,1,,'Werkstoffdichte'                   ,,'kg/dm3',Z
MM,AT,1, 280,1,1,,'Dynamikstufe'                      ,,'',Z
MM,AT,1, 290,1,1,,'Werkstoffkennung'                  ,,'',T
MM,AT,1, 340,1,1,,'Thickness Tolerance Plus'          ,,'mm',Z
MM,AT,1, 350,1,1,,'Thickness Tolerance Minus'         ,,'mm',Z
MM,AT,1, 370,1,1,,'AdvancedEvaporateSwitch'           ,,'',Z
MM,AT,1, 380,1,1,,'AdvancedEvaporateCircleRadius'     ,,'mm',Z
MM,AT,1, 390,1,1,,'Surface Optical Reflection Property',,'',Z
C
ZA,DA,1
DA,'SHT-1',{{SHEET_X2}},{{SHEET_Y2}},{{THICK2}},1,{{SHEET_X2}},{{SHEET_Y2}},'{{MATERIAL}}',{{DENSITY3}},0.0,'1.0038',
* 0.60,0.60,0,4.00,2
C
ENDE_SHEET_TECH
C
BEGIN_MACHINE_LOAD_DATA
C
ZA,MM,10
MM,AT,1,  10,1,1,,'Load Name'                         ,,'',T
MM,AT,1,  50,1,1,,'Loading Type'                      ,,'',Z
MM,AT,1,  60,1,1,,'Calibration Active'                ,,'Bool',Z
MM,AT,1, 100,1,1,,'Pallet Changer Type'               ,,'',Z
MM,AT,1, 110,1,1,,'Sheet Stop'                        ,,'',Z
MM,AT,1, 120,1,1,,'Measure Sheet Position'            ,,'',Z
MM,AT,1, 130,1,1,,'Measuring Range X'                 ,,'mm',Z
MM,AT,1, 140,1,1,,'Measuring Range Y'                 ,,'mm',Z
MM,AT,1, 150,1,1,,'Measuring Corner'                  ,,'',Z
MM,AT,1, 260,1,1,,'LoadingTime'                       ,,'s',Z
C
ZA,DA,1
DA,'SHL-1',1,1,1,1,1,50.00,50.00,1,8.00
C
ENDE_MACHINE_LOAD_DATA
C
BEGIN_LTT_STAMM
C
ZA,MM,417
MM,AT,1,  10,1,1,,'Tabellenidentifikator'             ,,'',T
MM,AT,1,  20,1,1,,'Bearbeiter'                        ,,'',T
MM,AT,1,  30,1,1,,'Erstellungsdatum'                  ,,'',T
MM,AT,1,  40,1,1,,'letzte Aenderung'                  ,,'',T
MM,AT,1,  50,1,1,,'Bemerkung'                         ,,'',T
MM,AT,1,  60,1,1,,'Einblendstatus'                    ,,'',Z
MM,AT,1,  70,1,1,,'Erstellungs-Einheit'               ,,'',Z
MM,AT,1,  80,1,1,,'Maschinentyp'                      ,,'',T
MM,AT,1,  90,1,1,,'Lasernennleistung'                 ,,'W',Z
MM,AT,1, 100,1,1,,'Material'                          ,,'',T
MM,AT,1, 110,1,1,,'Materialdicke'                     ,,'mm',Z
MM,AT,1, 120,1,1,,'Linsenbrennweite'                  ,,'in',Z
MM,AT,1, 130,1,1,,'Duesentyp Duesendurchmesser'       ,,'',T
MM,AT,1, 140,1,1,,'Schneidkopfnummer'                 ,,'',Z
MM,AT,1, 150,1,1,,'Gasspuelen Schneiden-Einst'        ,,'s',Z
MM,AT,1, 160,1,1,,'Gasspuelen Einst-Schneiden'        ,,'s',Z
MM,AT,1, 170,1,1,,'SCHN Einstellmass'                 ,,'mm',Z
MM,AT,1, 180,1,1,,'SCHN red. Beschleunigung'          ,,'m/s2',Z
MM,AT,1, 190,1,1,,'SCHN Beschleunigung'               ,,'m/s2',Z
MM,AT,1, 200,1,1,,'SCHN Eckenkuehlzeit'               ,,'s',Z
MM,AT,1, 210,1,1,,'SCHN V-Red AnschnittDickblech'     ,,'%',Z
MM,AT,1, 220,1,1,,'SCHN Gasart Schneiden'             ,,'',Z
MM,AT,1, 230,1,1,,'SCHN Gasart red. Schneiden'        ,,'',Z
MM,AT,1, 240,1,1,,'SCHN-GR Schnittspalt'              ,,'mm',Z
MM,AT,1, 250,1,1,,'SCHN-GR-N Laserleistung'           ,,'W',Z
MM,AT,1, 260,1,1,,'SCHN-GR-N Tastfrequenz'            ,,'Hz',Z
MM,AT,1, 270,1,1,,'SCHN-GR-N Geschwindigkeit'         ,,'m/min',Z
MM,AT,1, 280,1,1,,'SCHN-GR-N Duesenabstand'           ,,'mm',Z
MM,AT,1, 290,1,1,,'SCHN-GR-N Gasdruck'                ,,'bar',Z
MM,AT,1, 300,1,1,,'SCHN-GR-R Laserleistung'           ,,'W',Z
MM,AT,1, 310,1,1,,'SCHN-GR-R Tastfrequenz'            ,,'Hz',Z
MM,AT,1, 320,1,1,,'SCHN-GR-R Geschwindigkeit'         ,,'m/min',Z
MM,AT,1, 330,1,1,,'SCHN-GR-R Duesenabstand'           ,,'mm',Z
MM,AT,1, 340,1,1,,'SCHN-GR-R Gasdruck'                ,,'bar',Z
MM,AT,1, 350,1,1,,'SCHN-MI Schnittspalt'              ,,'mm',Z
MM,AT,1, 360,1,1,,'SCHN-MI-N Laserleistung'           ,,'W',Z
MM,AT,1, 370,1,1,,'SCHN-MI-N Tastfrequenz'            ,,'Hz',Z
MM,AT,1, 380,1,1,,'SCHN-MI-N Geschwindigkeit'         ,,'m/min',Z
MM,AT,1, 390,1,1,,'SCHN-MI-N Duesenabstand'           ,,'mm',Z
MM,AT,1, 400,1,1,,'SCHN-MI-N Gasdruck'                ,,'bar',Z
MM,AT,1, 410,1,1,,'SCHN-MI-R Laserleistung'           ,,'W',Z
MM,AT,1, 420,1,1,,'SCHN-MI-R Tastfrequenz'            ,,'Hz',Z
MM,AT,1, 430,1,1,,'SCHN-MI-R Geschwindigkeit'         ,,'m/min',Z
MM,AT,1, 440,1,1,,'SCHN-MI-R Duesenabstand'           ,,'mm',Z
MM,AT,1, 450,1,1,,'SCHN-MI-R Gasdruck'                ,,'bar',Z
MM,AT,1, 460,1,1,,'SCHN-KL Schnittspalt'              ,,'mm',Z
MM,AT,1, 470,1,1,,'SCHN-KL-N Laserleistung'           ,,'W',Z
MM,AT,1, 480,1,1,,'SCHN-KL-N Tastfrequenz'            ,,'Hz',Z
MM,AT,1, 490,1,1,,'SCHN-KL-N Geschwindigkeit'         ,,'m/min',Z
MM,AT,1, 500,1,1,,'SCHN-KL-N Duesenabstand'           ,,'mm',Z
MM,AT,1, 510,1,1,,'SCHN-KL-N Gasdruck'                ,,'bar',Z
MM,AT,1, 520,1,1,,'SCHN-KL-R Laserleistung'           ,,'W',Z
MM,AT,1, 530,1,1,,'SCHN-KL-R Tastfrequenz'            ,,'Hz',Z
MM,AT,1, 540,1,1,,'SCHN-KL-R Geschwindigkeit'         ,,'m/min',Z
MM,AT,1, 550,1,1,,'SCHN-KL-R Duesenabstand'           ,,'mm',Z
MM,AT,1, 560,1,1,,'SCHN-KL-R Gasdruck'                ,,'bar',Z
MM,AT,1, 570,1,1,,'EINS Einstellmass'                 ,,'mm',Z
MM,AT,1, 580,1,1,,'EINS-N Zeit'                       ,,'s',Z
MM,AT,1, 590,1,1,,'EINS-N Rampenzyklusnummer'         ,,'',Z
MM,AT,1, 600,1,1,,'EINS-N Duesenabstand'              ,,'mm',Z
MM,AT,1, 610,1,1,,'EINS-N Ausblaszeit'                ,,'s',Z
MM,AT,1, 620,1,1,,'EINS-N Gasart'                     ,,'',Z
MM,AT,1, 630,1,1,,'EINS-N Gasdruck'                   ,,'bar',Z
MM,AT,1, 640,1,1,,'EINS-N Oelspruehen'                ,,'',Z
MM,AT,1, 650,1,1,,'EINS-R Zeit'                       ,,'s',Z
MM,AT,1, 660,1,1,,'EINS-R Rampenzyklusnummer'         ,,'',Z
MM,AT,1, 670,1,1,,'EINS-R Duesenabstand'              ,,'mm',Z
MM,AT,1, 680,1,1,,'EINS-R Ausblaszeit'                ,,'s',Z
MM,AT,1, 690,1,1,,'EINS-R Gasart'                     ,,'',Z
MM,AT,1, 700,1,1,,'EINS-R Gasdruck'                   ,,'bar',Z
MM,AT,1, 710,1,1,,'EINS-R Oelspruehen'                ,,'',Z
MM,AT,1, 720,1,1,,'ABDA Einstellmass'                 ,,'mm',Z
MM,AT,1, 730,1,1,,'ABDA Zeit'                         ,,'s',Z
MM,AT,1, 740,1,1,,'ABDA Duesenabstand'                ,,'mm',Z
MM,AT,1, 750,1,1,,'ABDA Laserleistung'                ,,'W',Z
MM,AT,1, 760,1,1,,'ABDA Tastfrequenz'                 ,,'Hz',Z
MM,AT,1, 770,1,1,,'ABDA Geschwindigkeit'              ,,'m/min',Z
MM,AT,1, 780,1,1,,'ABDA Gasart'                       ,,'',Z
MM,AT,1, 790,1,1,,'ABDA Gasdruck'                     ,,'bar',Z
MM,AT,1, 800,1,1,,'KENN Einstellmass'                 ,,'mm',Z
MM,AT,1, 810,1,1,,'KENN Duesenabstand'                ,,'mm',Z
MM,AT,1, 820,1,1,,'KENN Laserleistung'                ,,'W',Z
MM,AT,1, 830,1,1,,'KENN Tastfrequenz'                 ,,'Hz',Z
MM,AT,1, 840,1,1,,'KENN Geschwindigkeit'              ,,'m/min',Z
MM,AT,1, 850,1,1,,'KENN Gasart'                       ,,'',Z
MM,AT,1, 860,1,1,,'KENN Gasdruck'                     ,,'bar',Z
MM,AT,1, 870,1,1,,'KOER-G Einstellmass'               ,,'mm',Z
MM,AT,1, 880,1,1,,'KOER-G Duesenabstand'              ,,'mm',Z
MM,AT,1, 890,1,1,,'KOER-G Laserleistung'              ,,'W',Z
MM,AT,1, 900,1,1,,'KOER-G Tastfrequenz'               ,,'Hz',Z
MM,AT,1, 910,1,1,,'KOER-G Geschwindigkeit'            ,,'m/min',Z
MM,AT,1, 920,1,1,,'KOER-G Gasart'                     ,,'',Z
MM,AT,1, 930,1,1,,'KOER-G Gasdruck'                   ,,'bar',Z
MM,AT,1, 940,1,1,,'KOER-P Einstechzeit'               ,,'s',Z
MM,AT,1, 950,1,1,,'KOER-P Rampenzyklusnummer'         ,,'',Z
MM,AT,1, 960,1,1,,'KOER-P Duesenabstand'              ,,'mm',Z
MM,AT,1, 970,1,1,,'KOER-P Gasart'                     ,,'',Z
MM,AT,1, 980,1,1,,'KOER-P Gasdruck'                   ,,'bar',Z
MM,AT,1, 990,1,1,,'PUNK Einstellmass'                 ,,'mm',Z
MM,AT,1,1000,1,1,,'PUNK-S Zeit'                       ,,'s',Z
MM,AT,1,1010,1,1,,'PUNK-S Rampenzyklusnummer'         ,,'',Z
MM,AT,1,1020,1,1,,'PUNK-S Duesenabstand'              ,,'mm',Z
MM,AT,1,1030,1,1,,'PUNK-S Gasart'                     ,,'',Z
MM,AT,1,1040,1,1,,'PUNK-S Gasdruck'                   ,,'bar',Z
MM,AT,1,1050,1,1,,'PUNK-F Zeit'                       ,,'s',Z
MM,AT,1,1060,1,1,,'PUNK-F Rampenzyklusnummer'         ,,'',Z
MM,AT,1,1070,1,1,,'PUNK-F Duesenabstand'              ,,'mm',Z
MM,AT,1,1080,1,1,,'PUNK-F Gasart'                     ,,'',Z
MM,AT,1,1090,1,1,,'PUNK-F Gasdruck'                   ,,'bar',Z
MM,AT,1,1100,1,1,,'TRUMPF-Kennung'                    ,,'',Z
MM,AT,1,1110,1,1,,'Vorschub Anf. aus Stanzloch'       ,,'%',Z
MM,AT,1,1120,1,1,,'SCHN-GR Einstellmass'              ,,'mm',Z
MM,AT,1,1130,1,1,,'SCHN-MI Einstellmass'              ,,'mm',Z
MM,AT,1,1140,1,1,,'SCHN-KL Einstellmass'              ,,'mm',Z
MM,AT,1,1150,1,1,,'EINS-N Zeit SprintLas'             ,,'s',Z
MM,AT,1,1160,1,1,,'SCHN hohe Beschleunigung'          ,,'m/s2',Z
MM,AT,1,1730,1,1,,'PlasmaLine Aktiv'                  ,,'',Z
MM,AT,1,1740,1,1,,'PlasmaLine-Schwellenwert 1'        ,,'%',Z
MM,AT,1,1750,1,1,,'PlasmaLine-Schwellenwert 2'        ,,'%',Z
MM,AT,1,1760,1,1,,'LLS - LFS Modus'                   ,,'',Z
MM,AT,1,1770,1,1,,'LLS obere Grenze in %'             ,,'%',Z
MM,AT,1,1780,1,1,,'Leistung bei oberer Grenze in %'   ,,'%',Z
MM,AT,1,1790,1,1,,'LLS untere Grenze in %'            ,,'%',Z
MM,AT,1,1800,1,1,,'Leistung bei unterer Grenze in %'  ,,'%',Z
MM,AT,1,1810,1,1,,'LFS obere Grenze in %'             ,,'%',Z
MM,AT,1,1820,1,1,,'Frequenz bei oberer Grenze in %'   ,,'%',Z
MM,AT,1,1830,1,1,,'LFS untere Grenze in %'            ,,'%',Z
MM,AT,1,1840,1,1,,'Frequenz bei unterer Grenze in %'  ,,'%',Z
MM,AT,1,1850,1,1,,'Sensorik Einstechen normal'        ,,'',Z
MM,AT,1,1860,1,1,,'Sensorik Einstechen sanft'         ,,'',Z
MM,AT,1,1870,1,1,,'SCHN-GR Strahldurchmesser'         ,,'mm',Z
MM,AT,1,1880,1,1,,'SCHN-MI Strahldurchmesser'         ,,'mm',Z
MM,AT,1,1890,1,1,,'SCHN-KL Strahldurchmesser'         ,,'mm',Z
MM,AT,1,1900,1,1,,'EINS Strahldurchmesser'            ,,'mm',Z
MM,AT,1,1910,1,1,,'ABDA Strahldurchmesser'            ,,'mm',Z
MM,AT,1,1920,1,1,,'KENN Strahldurchmesser'            ,,'mm',Z
MM,AT,1,1930,1,1,,'KOER Strahldurchmesser'            ,,'mm',Z
MM,AT,1,1940,1,1,,'PUNK Strahldurchmesser'            ,,'mm',Z
MM,AT,1,1950,1,1,,'LLS Geschw. bei oberer Grenze'     ,,'m/min',Z
MM,AT,1,1960,1,1,,'Leistung bei oberer Grenze'        ,,'W',Z
MM,AT,1,1970,1,1,,'LLS Geschw. bei unterer Grenze'    ,,'m/min',Z
MM,AT,1,1980,1,1,,'Leistung bei unterer Grenze'       ,,'W',Z
MM,AT,1,1990,1,1,,'LFS Geschw. bei oberer Grenze'     ,,'m/min',Z
MM,AT,1,2000,1,1,,'Frequenz bei oberer Grenze'        ,,'Hz',Z
MM,AT,1,2010,1,1,,'LFS Geschw. bei unterer Grenze'    ,,'m/min',Z
MM,AT,1,2020,1,1,,'Frequenz bei unterer Grenze'       ,,'Hz',Z
MM,AT,1,2030,1,1,,'EINS sanft Einstellmass'           ,,'mm',Z
MM,AT,1,2040,1,1,,'PlasmaLine Aktiv Mittlere Kontur'  ,,'',Z
MM,AT,1,2050,1,1,,'PlasmaLine Aktiv Kleine Kontur'    ,,'',Z
MM,AT,1,2060,1,1,,'Beschleunigung Sonderbearb.'       ,,'m/s2',Z
MM,AT,1,2070,1,1,,'PierceLine Strahldurchmesser'      ,,'mm',Z
MM,AT,1,2080,1,1,,'PierceLine-N Einstellmass'         ,,'mm',Z
MM,AT,1,2090,1,1,,'PierceLine-N Zeit'                 ,,'s',Z
MM,AT,1,2100,1,1,,'PierceLine-N Rampenzyklusnummer'   ,,'',Z
MM,AT,1,2110,1,1,,'PierceLine-N Duesenabstand'        ,,'mm',Z
MM,AT,1,2120,1,1,,'PierceLine-N Ausblaszeit'          ,,'s',Z
MM,AT,1,2130,1,1,,'PierceLine-N Gasart'               ,,'',Z
MM,AT,1,2140,1,1,,'PierceLine-N Gasdruck'             ,,'bar',Z
MM,AT,1,2150,1,1,,'PierceLine-N Oelspruehen'          ,,'',Z
MM,AT,1,2160,1,1,,'PierceLine-N Sensortyp'            ,,'',Z
MM,AT,1,2170,1,1,,'PierceLine-N Querblasen'           ,,'Bool',Z
MM,AT,1,2180,1,1,,'PierceLine-R Einstellmass'         ,,'mm',Z
MM,AT,1,2190,1,1,,'PierceLine-R Zeit'                 ,,'s',Z
MM,AT,1,2200,1,1,,'PierceLine-R Rampenzyklusnummer'   ,,'',Z
MM,AT,1,2210,1,1,,'PierceLine-R Duesenabstand'        ,,'mm',Z
MM,AT,1,2220,1,1,,'PierceLine-R Ausblaszeit'          ,,'s',Z
MM,AT,1,2230,1,1,,'PierceLine-R Gasart'               ,,'',Z
MM,AT,1,2240,1,1,,'PierceLine-R Gasdruck'             ,,'bar',Z
MM,AT,1,2250,1,1,,'PierceLine-R Oelspruehen'          ,,'',Z
MM,AT,1,2260,1,1,,'PierceLine-R Sensortyp'            ,,'',Z
MM,AT,1,2270,1,1,,'PierceLine-R Querblasen'           ,,'Bool',Z
MM,AT,1,2280,1,1,,'SCHN hohe Beschleun. Kinematik 2'  ,,'m/s2',Z
MM,AT,1,2290,1,1,,'Material-Standard'                 ,,'',Z
MM,AT,1,2300,1,1,,'Ausgangstabelle'                   ,,'',T
MM,AT,1,2310,1,1,,'Offset Einstellmass'               ,,'mm',Z
MM,AT,1,2320,1,1,,'SCHN hohe Beschleun. 2. X-Achse'   ,,'m/s2',Z
MM,AT,1,2330,1,1,,'Laserheadtype'                     ,,'',Z
MM,AT,1,2340,1,1,,'Schneidkopf Generation'            ,,'',Z
MM,AT,1,2350,1,1,,'Schneidkopf Identifikation'        ,,'',Z
MM,AT,1,2360,1,1,,'untere Grenzgeschw. AWS. Kennz.'   ,,'m/min',Z
MM,AT,1,2370,1,1,,'Leistung bei unterer Grenze Kennz.',,'W',Z
MM,AT,1,2380,1,1,,'untere Grenzgeschw. AWS. Abda.'    ,,'m/min',Z
MM,AT,1,2390,1,1,,'Leistung bei unterer Grenze Abda.' ,,'W',Z
MM,AT,1,2400,1,1,,'Frequenz bei unterer Grenze Kennz.',,'Hz',Z
MM,AT,1,2410,1,1,,'Frequenz bei unterer Grenze Abda.' ,,'Hz',Z
MM,AT,1,2420,1,1,,'SCHN normale Beschleun. 2. Y-Achse',,'m/s2',Z
MM,AT,1,2430,1,1,,'SCHN normale Beschleun. 2. X-Achse',,'m/s2',Z
MM,AT,1,2440,1,1,,'Linsenbrennweite metr. SchnKopftyp 7',,'mm',Z
MM,AT,1,2450,1,1,,'Geschw. AWS Mittl. Stuetzpkt Leist.Steu.',,'m/min',Z
MM,AT,1,2460,1,1,,'Leistg AWS Mittl. Stuetzpkt Leist.Steu.',,'W',Z
MM,AT,1,2470,1,1,,'Geschw. AWS Mittl. Stuetzpkt Freq.Steu.',,'m/min',Z
MM,AT,1,2480,1,1,,'Freq. AWS Mittl. Stuetzpkt Freq.Steu.',,'Hz',Z
MM,AT,1,2490,1,1,,'Aktivierung AWS Mittlere Kontur'   ,,'',Z
MM,AT,1,2500,1,1,,'PulsePower Regulation'             ,,'W',Z
MM,AT,1,2510,1,1,,'Approachmode Large Contour'        ,,'',Z
MM,AT,1,2520,1,1,,'Approachmode Medium Contour'       ,,'',Z
MM,AT,1,2530,1,1,,'Approachmode Small Contour'        ,,'',Z
MM,AT,1,2540,1,1,,'PierceLine-N Einstellmass vollsyn.',,'mm',Z
MM,AT,1,2550,1,1,,'PierceLine-N Zeit vollsyn.'        ,,'s',Z
MM,AT,1,2560,1,1,,'PierceLine-N Gasdruck vollsyn.'    ,,'bar',Z
MM,AT,1,2570,1,1,,'PierceLine-R Einstellmass vollsyn.',,'mm',Z
MM,AT,1,2580,1,1,,'PierceLine-R Zeit vollsyn.'        ,,'s',Z
MM,AT,1,2590,1,1,,'PierceLine-R Gasdruck vollsyn.'    ,,'bar',Z
MM,AT,1,2600,1,1,,'Base Name'                         ,,'',T
MM,AT,1,2610,1,1,,'Dimension Machine Min.'            ,,'mm',Z
MM,AT,1,2620,1,1,,'Dimension Machine Max.'            ,,'mm',Z
MM,AT,1,2630,1,1,,'ISO-Material Name'                 ,,'',T
MM,AT,1,2640,1,1,,'Laser Type'                        ,,'',T
MM,AT,1,2650,1,1,,'Filter FoilType'                   ,,'',Z
MM,AT,1,2660,1,1,,'Filter Suitable For Coating'       ,,'',Z
MM,AT,1,2670,1,1,,'Filter Processing Technology 1'    ,,'',Z
MM,AT,1,2680,1,1,,'Filter Processing Technology 2'    ,,'',Z
MM,AT,1,2700,1,1,,'Cut Change Mode Large'             ,,'',Z
MM,AT,1,2710,1,1,,'Cut Change Mode Medium'            ,,'',Z
MM,AT,1,2720,1,1,,'Cut Change Mode Small'             ,,'',Z
MM,AT,1,2730,1,1,,'Cut Change Path Length Large'      ,,'mm',Z
MM,AT,1,2740,1,1,,'Cut Change Path Length Medium'     ,,'mm',Z
MM,AT,1,2750,1,1,,'Cut Change Path Length Small'      ,,'mm',Z
MM,AT,1,2760,1,1,,'Cut Change Start Setting Value Large',,'mm',Z
MM,AT,1,2770,1,1,,'Cut Change Start Setting Value Medium',,'mm',Z
MM,AT,1,2780,1,1,,'Cut Change Start Setting Value Small',,'mm',Z
MM,AT,1,2790,1,1,,'EINST_NOR_QUERBLASEN'              ,,'Bool',Z
MM,AT,1,2800,1,1,,'EINST_SAN_QUERBLASEN'              ,,'Bool',Z
MM,AT,1,2810,1,1,,'SALES_STATUS'                      ,,'',Z
MM,AT,1,2820,1,1,,'SCH_KL_RED_FOKUSLAGE'              ,,'mm',Z
MM,AT,1,2830,1,1,,'SCH_MI_RED_FOKUSLAGE'              ,,'mm',Z
MM,AT,1,2840,1,1,,'SCH_GR_RED_FOKUSLAGE'              ,,'mm',Z
MM,AT,1,2850,1,1,,'SCHN-GR-R Fokuslage LI'            ,,'mm',Z
MM,AT,1,2860,1,1,,'SCHN-GR-R Geschwindigkeit LI'      ,,'m/min',Z
MM,AT,1,2870,1,1,,'SCHN-GR-R Duesenabstand LI'        ,,'mm',Z
MM,AT,1,2880,1,1,,'SCHN-GR-R Gasdruck LI'             ,,'bar',Z
MM,AT,1,2890,1,1,,'SCHN-MI-R Fokuslage LI'            ,,'mm',Z
MM,AT,1,2900,1,1,,'SCHN-MI-R Geschwindigkeit LI'      ,,'m/min',Z
MM,AT,1,2910,1,1,,'SCHN-MI-R Duesenabstand LI'        ,,'mm',Z
MM,AT,1,2920,1,1,,'SCHN-MI-R Gasdruck LI'             ,,'bar',Z
MM,AT,1,2930,1,1,,'SCHN-KL-R Fokuslage LI'            ,,'mm',Z
MM,AT,1,2940,1,1,,'SCHN-KL-R Geschwindigkeit LI'      ,,'m/min',Z
MM,AT,1,2950,1,1,,'SCHN-KL-R Duesenabstand LI'        ,,'mm',Z
MM,AT,1,2960,1,1,,'SCHN-KL-R Gasdruck LI'             ,,'bar',Z
MM,AT,1,2970,1,1,,'SCHN-GR Fokus DM'                  ,,'um',Z
MM,AT,1,2980,1,1,,'SCHN-MI Fokus DM'                  ,,'um',Z
MM,AT,1,2990,1,1,,'SCHN-KL Fokus DM'                  ,,'um',Z
MM,AT,1,3000,1,1,,'PierceLine-N Fokus DM'             ,,'um',Z
MM,AT,1,3010,1,1,,'PierceLine-R Fokus DM'             ,,'um',Z
MM,AT,1,3020,1,1,,'ABDA Fokus DM'                     ,,'um',Z
MM,AT,1,3030,1,1,,'KENNZ Fokus DM'                    ,,'um',Z
MM,AT,1,3040,1,1,,'KOER Fokus DM'                     ,,'um',Z
MM,AT,1,3050,1,1,,'PUNK Fokus DM'                     ,,'um',Z
MM,AT,1,3060,1,1,,'EINS-R Querblasdruck'              ,,'bar',Z
MM,AT,1,3070,1,1,,'EINS-N Querblasdruck'              ,,'bar',Z
MM,AT,1,3080,1,1,,'PierceLine-R Querblasdruck'        ,,'bar',Z
MM,AT,1,3090,1,1,,'PierceLine-N Querblasdruck'        ,,'bar',Z
MM,AT,1,3100,1,1,,'FiberOpticCableDiameter'           ,,'um',Z
MM,AT,1,3130,1,1,,'SCHN-KL-N Pulse Power'             ,,'W',Z
MM,AT,1,3140,1,1,,'SCHN-MI-N Pulse Power'             ,,'W',Z
MM,AT,1,3150,1,1,,'SCHN-GR-N Pulse Power'             ,,'W',Z
MM,AT,1,3160,1,1,,'KENNZ Pulse Power'                 ,,'W',Z
MM,AT,1,3180,1,1,,'WaterSprayAmountSmall'             ,,'ml/min',Z
MM,AT,1,3190,1,1,,'WaterSprayAmountMedium'            ,,'ml/min',Z
MM,AT,1,3200,1,1,,'WaterSprayAmountLarge'             ,,'ml/min',Z
MM,AT,1,3210,1,1,,'WaterSprayCutBeginTime'            ,,'s',Z
MM,AT,1,3220,1,1,,'WaterSprayCutEndTime'              ,,'s',Z
MM,AT,1,3230,1,1,,'MaterialCharacteristicCurve'       ,,'',Z
MM,AT,1,3360,1,1,,'Variant'                           ,,'',Z
MM,AT,1,3370,1,1,,'Fokusdurchmesser f. Einstechen normal o. PCS',,'um',Z
MM,AT,1,3380,1,1,,'Fokusdurchmesser f. Einstechen sanft o. PCS',,'um',Z
MM,AT,1,3610,1,1,,'SCH_GR_NOR_GESCHW_MIN'             ,,'m/min',Z
MM,AT,1,3620,1,1,,'TargetTechnology'                  ,,'',Z
MM,AT,1,3630,1,1,,'CuttingHeadQuantity'               ,,'',Z
MM,AT,1,3640,1,1,,'EINST_SAN_STRAHL_DM_PCS'           ,,'mm',Z
MM,AT,1,3650,1,1,,'FocusShiftShortestBeamPath'        ,,'mm',Z
MM,AT,1,3660,1,1,,'FocusShiftLongestBeamPath'         ,,'mm',Z
MM,AT,1,3670,1,1,,'Internal Code'                     ,,'',Z
MM,AT,1,3680,1,1,,'EINST_SAN_STRAHL_DM'               ,,'mm',Z
MM,AT,1,3690,1,1,,'FiberOpticCableCladdingDiameter'   ,,'um',Z
MM,AT,1,3700,1,1,,'EINST_SAN_MODUS_PCS'               ,,'',Z
MM,AT,1,3710,1,1,,'PierceLine-R Einstellmass Stufe 2' ,,'mm',Z
MM,AT,1,3720,1,1,,'PierceLine-R Fokus DM Stufe 2'     ,,'um',Z
MM,AT,1,3730,1,1,,'EINST_SAN_STRAHL_DM_PCS Stufe 2'   ,,'mm',Z
MM,AT,1,3740,1,1,,'PierceLine-R Zeit Stufe 2'         ,,'s',Z
MM,AT,1,3750,1,1,,'PierceLine-R Rampenzyklusnummer Stufe 2',,'',Z
MM,AT,1,3760,1,1,,'PierceLine-R Duesenabstand Stufe 2',,'mm',Z
MM,AT,1,3770,1,1,,'PierceLine-R Ausblaszeit Stufe 2'  ,,'s',Z
MM,AT,1,3780,1,1,,'PierceLine-R Gasart Stufe 2'       ,,'',Z
MM,AT,1,3790,1,1,,'PierceLine-R Gasdruck Stufe 2'     ,,'bar',Z
MM,AT,1,3800,1,1,,'PierceLine-R Oelspruehen Stufe 2'  ,,'',Z
MM,AT,1,3810,1,1,,'PierceLine-R Sensortyp Stufe 2'    ,,'',Z
MM,AT,1,3820,1,1,,'PierceLine-R Querblasen Stufe 2'   ,,'',Z
MM,AT,1,3830,1,1,,'PierceLine-R Querblasdruck Stufe 2',,'bar',Z
MM,AT,1,3840,1,1,,'PierceLine-R Einstellmass Stufe 3' ,,'mm',Z
MM,AT,1,3850,1,1,,'PierceLine-R Fokus DM Stufe 3'     ,,'um',Z
MM,AT,1,3860,1,1,,'EINST_SAN_STRAHL_DM_PCS Stufe 3'   ,,'mm',Z
MM,AT,1,3870,1,1,,'PierceLine-R Zeit Stufe 3'         ,,'s',Z
MM,AT,1,3880,1,1,,'PierceLine-R Rampenzyklusnummer Stufe 3',,'',Z
MM,AT,1,3890,1,1,,'PierceLine-R Duesenabstand Stufe 3',,'mm',Z
MM,AT,1,3900,1,1,,'PierceLine-R Ausblaszeit Stufe 3'  ,,'s',Z
MM,AT,1,3910,1,1,,'PierceLine-R Gasart Stufe 3'       ,,'',Z
MM,AT,1,3920,1,1,,'PierceLine-R Gasdruck Stufe 3'     ,,'bar',Z
MM,AT,1,3930,1,1,,'PierceLine-R Oelspruehen Stufe 3'  ,,'',Z
MM,AT,1,3940,1,1,,'PierceLine-R Sensortyp Stufe 3'    ,,'',Z
MM,AT,1,3950,1,1,,'PierceLine-R Querblasen Stufe 3'   ,,'',Z
MM,AT,1,3960,1,1,,'PierceLine-R Querblasdruck Stufe 3',,'bar',Z
MM,AT,1,3980,1,1,,'PierceLine-R Querblasen Stufe 1'   ,,'',Z
MM,AT,1,3990,1,1,,'EINST_NOR_MODUS_PCS'               ,,'',Z
MM,AT,1,4000,1,1,,'AUFWEIT_ALL Leistung'              ,,'W',Z
MM,AT,1,4010,1,1,,'AUFWEIT_ALL Tastfrequenz'          ,,'Hz',Z
MM,AT,1,4020,1,1,,'AUFWEIT_ALL Pulse Power'           ,,'W',Z
MM,AT,1,4030,1,1,,'AUFWEIT_ALL Geschwindigkeit'       ,,'m/min',Z
MM,AT,1,4040,1,1,,'AUFWEIT_ALL Duesenabstand'         ,,'mm',Z
MM,AT,1,4050,1,1,,'AUFWEIT_ALL Gasdruck'              ,,'bar',Z
MM,AT,1,4060,1,1,,'AUFWEIT_ALL Gasart'                ,,'',Z
MM,AT,1,4070,1,1,,'AUFWEIT_1 Einstellmass'            ,,'mm',Z
MM,AT,1,4080,1,1,,'AUFWEIT_1 Strahldurchmesser'       ,,'mm',Z
MM,AT,1,4090,1,1,,'AUFWEIT_1 Fokus DM'                ,,'um',Z
MM,AT,1,4100,1,1,,'AUFWEIT_1 Radius'                  ,,'mm',Z
MM,AT,1,4110,1,1,,'AUFWEIT_2 Einstellmass'            ,,'mm',Z
MM,AT,1,4120,1,1,,'AUFWEIT_2 Strahldurchmesser'       ,,'mm',Z
MM,AT,1,4130,1,1,,'AUFWEIT_2 Fokus DM'                ,,'um',Z
MM,AT,1,4140,1,1,,'AUFWEIT_2 Radius'                  ,,'mm',Z
MM,AT,1,4150,1,1,,'LT2_DMC_LSTG'                      ,,'W',Z
MM,AT,1,4160,1,1,,'LT2_DMC_TASTFR'                    ,,'Hz',Z
MM,AT,1,4170,1,1,,'LT2_DMC_PULSEPOWER'                ,,'W',Z
MM,AT,1,4180,1,1,,'LT2_DMC_GESCHW'                    ,,'m/min',Z
MM,AT,1,4190,1,1,,'LT2_DMC_DUESENABST'                ,,'mm',Z
MM,AT,1,4200,1,1,,'LT2_DMC_GASDRUCK'                  ,,'bar',Z
MM,AT,1,4210,1,1,,'LT2_DMC_GASART'                    ,,'',Z
MM,AT,1,4220,1,1,,'LT2_DMC_FOKUSLAGE'                 ,,'mm',Z
MM,AT,1,4230,1,1,,'LT2_DMC_STRAHL_DM'                 ,,'mm',Z
MM,AT,1,4240,1,1,,'LT2_DMC_FOKUS_DM'                  ,,'um',Z
MM,AT,1,4280,1,1,,'KOE_PulsePower'                    ,,'W',Z
MM,AT,1,4290,1,1,,'ABD_PulsePower'                    ,,'W',Z
MM,AT,1,4320,1,1,,'LT2_SharpCornerReducedSpeedLarge'  ,,'%',Z
MM,AT,1,4330,1,1,,'LT2_SharpCornerReducedSpeedMedium' ,,'%',Z
MM,AT,1,4340,1,1,,'LT2_SharpCornerReducedSpeedSmall'  ,,'%',Z
MM,AT,1,4350,1,1,,'LT2_SharpCornerPathLenghtReducedSpeedLarge',,'mm',Z
MM,AT,1,4360,1,1,,'LT2_SharpCornerPathLenghtReducedSpeedMedium',,'mm',Z
MM,AT,1,4370,1,1,,'LT2_SharpCornerPathLenghtReducedSpeedSmall',,'mm',Z
MM,AT,1,4380,1,1,,'LT2_SharpCornerFocusOffsetLarge'   ,,'mm',Z
MM,AT,1,4390,1,1,,'LT2_SharpCornerFocusOffsetMedium'  ,,'mm',Z
MM,AT,1,4400,1,1,,'LT2_SharpCornerFocusOffsetSmall'   ,,'mm',Z
MM,AT,1,4410,1,1,,'LT2_SharpCornerPathLengthAccelerationLarge',,'mm',Z
MM,AT,1,4420,1,1,,'LT2_SharpCornerPathLengthAccelerationMedium',,'mm',Z
MM,AT,1,4430,1,1,,'LT2_SharpCornerPathLengthAccelerationSmall',,'mm',Z
MM,AT,1,4440,1,1,,'Required software functions'       ,,'',Z
MM,AT,1,4490,1,1,,'LT2_NumericalAperture'             ,,'',Z
MM,AT,1,4500,1,1,,'LLS Geschw. bei unterer Grenze (3)',,'m/min',Z
MM,AT,1,4510,1,1,,'Leistung bei unterer Grenze (3)'   ,,'W',Z
MM,AT,1,4520,1,1,,'LFS Geschw. bei unterer Grenze (3)',,'m/min',Z
MM,AT,1,4530,1,1,,'Frequenz bei unterer Grenze (3)'   ,,'Hz',Z
MM,AT,1,4540,1,1,,'Materialnummer (Duese)'            ,,'',T
MM,AT,1,4550,1,1,,'ControlLine: Schwellenwert'        ,,'%',Z
MM,AT,1,4560,1,1,,'ControlLine Aktiv Große Kontur'    ,,'Bool',Z
MM,AT,1,4570,1,1,,'ControlLine Aktiv Mittlere Kontur' ,,'Bool',Z
MM,AT,1,4580,1,1,,'ControlLine Aktiv Kleine Kontur'   ,,'Bool',Z
MM,AT,1,4590,1,1,,'PierceLine Strahldurchmesser (schnell)',,'mm',Z
MM,AT,1,4600,1,1,,'PierceLine-N Einstellmass (schnell)',,'mm',Z
MM,AT,1,4610,1,1,,'PierceLine-N Zeit (schnell)'       ,,'s',Z
MM,AT,1,4620,1,1,,'PierceLine-N Rampenzyklusnummer (schnell)',,'',Z
MM,AT,1,4630,1,1,,'PierceLine-N Duesenabstand (schnell)',,'mm',Z
MM,AT,1,4640,1,1,,'PierceLine-N Ausblaszeit (schnell)',,'s',Z
MM,AT,1,4650,1,1,,'PierceLine-N Gasart (schnell)'     ,,'',Z
MM,AT,1,4660,1,1,,'PierceLine-N Gasdruck (schnell)'   ,,'bar',Z
MM,AT,1,4670,1,1,,'PierceLine-N Oelspruehen (schnell)',,'',Z
MM,AT,1,4680,1,1,,'PierceLine-N Sensortyp (schnell)'  ,,'',Z
MM,AT,1,4690,1,1,,'PierceLine-N Querblasen (schnell)' ,,'Bool',Z
MM,AT,1,4700,1,1,,'PierceLine-N Fokus DM (schnell)'   ,,'um',Z
MM,AT,1,4710,1,1,,'PierceLine-N Querblasdruck (schnell)',,'bar',Z
MM,AT,1,4720,1,1,,'EINST_NOR_MODUS_PCS_SCHNELL'       ,,'',Z
MM,AT,1,4730,1,1,,'Abdampfen mit aktivem Querblasen'  ,,'Bool',Z
MM,AT,1,4740,1,1,,'Gasdruck für Querblasen bei Abdampfen',,'bar',Z
MM,AT,1,4750,1,1,,'Encryption mode'                   ,,'',Z
MM,AT,1,4760,1,1,,'PierceLine-R Erwartete Zeit'       ,,'s',Z
MM,AT,1,4770,1,1,,'PierceLine-R Erwartete Zeit Stufe 2',,'s',Z
MM,AT,1,4780,1,1,,'PierceLine-R Erwartete Zeit Stufe 3',,'s',Z
MM,AT,1,4790,1,1,,'PierceLine-N Erwartete Zeit'       ,,'s',Z
MM,AT,1,4800,1,1,,'PierceLine-N Erwartete Zeit schnell',,'s',Z
MM,AT,1,4810,1,1,,'NanoJoint Leistung'                ,,'W',Z
MM,AT,1,4820,1,1,,'NanoJoint Geschwindigkeit'         ,,'m/min',Z
MM,AT,1,4830,1,1,,'NanoJoint Gasdruck'                ,,'bar',Z
MM,AT,1,4840,1,1,,'NanoJoint Abrampen (Laenge 1)'     ,,'mm',Z
MM,AT,1,4850,1,1,,'NanoJoint Sockel (Laenge 2)'       ,,'mm',Z
MM,AT,1,4860,1,1,,'NanoJoint Auframpen (Laenge 3)'    ,,'mm',Z
MM,AT,1,4870,1,1,,'LT2_EINST_NOR_MODUS'               ,,'',Z
MM,AT,1,4880,1,1,,'SCH_GR VariMode'                   ,,'',Z
MM,AT,1,4881,1,1,,'SCH_MI VariMode'                   ,,'',Z
MM,AT,1,4882,1,1,,'SCH_KL VariMode'                   ,,'',Z
MM,AT,1,4883,1,1,,'EINST_NOR VariMode'                ,,'',Z
MM,AT,1,4884,1,1,,'EINST_SAN VariMode'                ,,'',Z
MM,AT,1,4885,1,1,,'EINST_NOR VariMode PCS'            ,,'',Z
MM,AT,1,4886,1,1,,'EINST_NOR VariMode PCS Schnell'    ,,'',Z
MM,AT,1,4887,1,1,,'EINST_SAN VariMode PCS'            ,,'',Z
MM,AT,1,4888,1,1,,'EINST_SAN VariMode PCS_2'          ,,'',Z
MM,AT,1,4889,1,1,,'EINST_SAN VariMode PCS_3'          ,,'',Z
MM,AT,1,4890,1,1,,'AUFWEIT_1 VariMode'                ,,'',Z
MM,AT,1,4891,1,1,,'AUFWEIT_2 VariMode'                ,,'',Z
MM,AT,1,4892,1,1,,'ABDA VariMode'                     ,,'',Z
MM,AT,1,4893,1,1,,'KENN VariMode'                     ,,'',Z
MM,AT,1,4894,1,1,,'DMC VariMode'                      ,,'',Z
MM,AT,1,4895,1,1,,'KOER VariMode'                     ,,'',Z
MM,AT,1,4896,1,1,,'PUNK VariMode'                     ,,'',Z
MM,AT,1,4900,1,1,,'LT2_SCH_GR_RING_LASER_POWER'       ,,'W',Z
MM,AT,1,4910,1,1,,'LT2_SCH_MI_RING_LASER_POWER'       ,,'W',Z
MM,AT,1,4920,1,1,,'LT2_SCH_KL_RING_LASER_POWER'       ,,'W',Z
MM,AT,1,4940,1,1,,'LT2_ALL_SETTING_VALUE_COLD'        ,,'',Z
MM,AT,1,4950,1,1,,'LT2_KEN_QUERBLASEN'                ,,'',Z
MM,AT,1,4960,1,1,,'LT2_DMC_QUERBLASEN'                ,,'',Z
MM,AT,1,4970,1,1,,'LT2_KEN_QUERBLASDRUCK'             ,,'bar',Z
MM,AT,1,4980,1,1,,'LT2_DMC_QUERBLASDRUCK'             ,,'bar',Z
MM,AT,1,4990,1,1,,'LT2_ALL_GASART_ANSCHLUSS3'         ,,'',Z
MM,AT,1,5000,1,1,,'LT2_PERCENTAGE_SECONDARY_GAS'      ,,'%',Z
MM,AT,1,5010,1,1,,'LT2_KOE_PUN_QUERBLASEN'            ,,'',Z
MM,AT,1,5020,1,1,,'LT2_KOE_PUN_QUERBLASDRUCK'         ,,'bar',Z
MM,AT,1,5030,1,1,,'LT2_EINST_SAN_PULSEPOWER_PCS'      ,,'W',Z
MM,AT,1,5040,1,1,,'LT2_EINST_SAN_PULSEPOWER_PCS_2'    ,,'W',Z
MM,AT,1,5050,1,1,,'LT2_EINST_SAN_PULSEPOWER_PCS_3'    ,,'W',Z
MM,AT,1,5060,1,1,,'LT2_ContourEndRampDownDistance'    ,,'mm',Z
MM,AT,1,5070,1,1,,'LT2_ContourEndRampDownVelocityEnd' ,,'m/min',Z
C
ZA,DA,1
DA,'ST050MD0-N2S0-30-2','TRUMPF\zaissjo','28.06.13','',
* 'St37 5.0mm 4000W 200mm N2 HD TC30 Standard',1,0,'TC30',4000,'St37-50',5.00,
* 7.90,'EAA27',1,6.00,1.00,-4.00,4.000,6.000,0.00,0.0,2,2,0.22,4000,20000,
* 4.700,1.00,18.0,1700,150,1.000,1.00,14.0,0.20,1600,80,0.800,1.00,12.0,1600,
* 80,0.400,2.00,12.0,0.20,1600,80,0.800,1.00,12.0,1600,80,0.400,2.00,12.0,
* -1.00,-1.00,-1,-1.00,-1.00,-1,-1.0,-1,-1.00,-1,-1.00,-1.00,-1,-1.0,-1,0.00,
* 0.10,20.00,100,20000,15.000,2,2.0,-3.00,6.00,300,20000,15.000,2,3.0,-3.00,
* 6.00,300,20000,3.000,2,3.0,0.30,12,12.00,2,5.0,0.00,0.30,15,8.00,2,0.3,0.50,
* 15,8.00,2,0.3,0,0.0,-4.00,-5.00,-5.00,0.25,10.000,0,-1.0,-1.0,0,100.0,100.0,
* 0.0,100.0,100.0,100.0,0.0,100.0,0,0,0.00,0.00,0.00,0.00,0.00,0.00,0.00,0.00,
* 4.700,4000,0.000,4000,4.700,20000,0.000,20000,-1.00,0,0,15.000,0.00,-5.50,
* 0.14,3,6.00,0.00,2,12.0,0,3,1,-8.00,1.00,28,6.00,0.00,2,2.0,0,3,1,-99.000,0,
* 'ST050MD0-N2S0-30-2',0.00,17.000,12,7,407,1.000,150,2.000,100,20000,20000,
* -99.000,17.000,200,-1.000,-1,-1.000,-1,0,4000,0,0,0,-1.00,-1.00,-1.0,-1.00,
* -1.00,-1.0,'ST050MD0-N2S0-30-2',0,99999,'1.0038','DK',0,0,2,0,0,0,0,0.00,
* 0.00,0.00,9999.00,9999.00,9999.00,1,0,0,-99.00,-99.00,-99.00,-99.00,0.000,
* 0.00,0.0,-99.00,0.000,0.00,0.0,-99.00,0.000,0.00,0.0,150,150,150,150,150,
* 150,150,150,150,3.0,3.0,3.0,3.0,75,3000,3000,4000,3000,0,0,0,0.0,0.0,0,1,
* 150,150,0.000,1,1,0.00,0.00,0.00,2,0.00,0,1,-99.00,150,0.00,-1.00,0,-1.00,
* -1.00,-1,-1.0,-1,-1,0,-1.0,-99.00,150,0.00,-1.00,0,-1.00,-1.00,-1,-1.0,-1,
* -1,0,-1.0,1,1,4000,20000,4000,2.000,2.00,12.0,2,-6.00,0,150,0.00,-6.00,0,
* 150,0.00,200,650,500,4.500,18.000,16.000,2,-7.000,0,150,3000,4000,0.0,0.0,
* 0.0,0.00,0.00,0.00,0.00,0.00,0.00,0.00,0.00,0.00,0,-1,0.000,4000,0.000,
* 20000,'',80,1,0,0,0.00,-5.50,0.14,3,6.00,0.00,2,12.0,0,3,1,150,3.0,1,0,3.5,
* 0,-1.00,-1.00,-1.00,-1.00,-1.00,-1,4.70,18.00,0.00,0.00,0.00,1,0,0,0,0,0,0,
* 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.0,0.0,0,0.0,0,0.0,4000,4000,4000,0.00,
* 0.000
C
ENDE_LTT_STAMM
C
BEGIN_LTT_CALLS
C
ZA,MM,1
MM,AT,1,  10,1,1,,'Tabellenidentifikator'             ,,'',T
C
ZA,DA,1
DA,'ST050MD0-N2S0-30-2'
C
ENDE_LTT_CALLS
C
BEGIN_PARTS_IN_PROGRAM
C
ZA,MM,23
MM,AT,1,  10,1,1,,'Hauptprogrammname'                 ,,'',T
MM,AT,1,  20,1,1,,'reserviert'                        ,,'',T
MM,AT,1,  30,1,1,,'Teil-Identnummer'                  ,,'',T
MM,AT,1,  40,1,1,,'reserviert'                        ,,'',Z
MM,AT,1,  50,1,1,,'Geometriefilename'                 ,,'',T
MM,AT,1,  60,1,1,,'Anzahl'                            ,,'',Z
MM,AT,1,  70,1,1,,'Geometriefilename (einf.Darstl)'   ,,'',T
MM,AT,1,  80,1,1,,'Bearbeitungszeit'                  ,,'min',Z
MM,AT,1,  90,1,1,,'Flaeche'                           ,,'mm2',Z
MM,AT,1, 100,1,1,,'ToPs-Zeichnungskunde'              ,,'',T
MM,AT,1, 110,1,1,,'ToPs-Teile-Nummerierung'           ,,'',T
MM,AT,1, 120,1,1,,'ToPs-Zeichnungsname'               ,,'',T
MM,AT,1, 130,1,1,,'Abmessung X'                       ,,'mm',Z
MM,AT,1, 140,1,1,,'Abmessung Y'                       ,,'mm',Z
MM,AT,1, 170,1,1,,'Verbuchungsteil'                   ,,'Bool',Z
MM,AT,1, 180,1,1,,'Offset X (Urspr. zu Schwerpkt.)'   ,,'mm',Z
MM,AT,1, 190,1,1,,'Offset Y (Urspr. zu Schwerpkt.)'   ,,'mm',Z
MM,AT,1, 200,1,1,,'Bearbeitungszeit PierceLine'       ,,'min',Z
MM,AT,1, 210,1,1,,'Schneidlänge'                      ,,'mm',Z
MM,AT,1, 240,1,1,,'Part Type Index'                   ,,'',Z
MM,AT,1, 250,1,1,,'AmountMirroredParts'               ,,'',Z
MM,AT,1, 260,1,1,,'Part Angle In File'                ,,'deg',Z
MM,AT,1, 500,1,1,,'TRUMPF-Kennung'                    ,,'',Z
C
ZA,DA,1
DA,'{{PROGNAME}}','0','{{PART_ID}}',0,'{{PART_ID}}.geo',{{QTY}},'{{PART_ID}}',{{PART_TIME_MIN4}},
* {{AREA}},'','1','',{{DIM_X3}},{{DIM_Y3}},1,{{CG_X3}},{{CG_Y3}},{{PART_TIME_MIN4}},{{PART_CUT_LEN}},1,
* 0,0.00,1
C
ENDE_PARTS_IN_PROGRAM
C
BEGIN_PARTS_IN_PROGRAM_POS
C
ZA,MM,20
MM,AT,1,  10,1,1,,'laufende Nummer gefertigtes Teil'  ,,'',Z
MM,AT,1,  20,1,1,,'Hauptprogrammname'                 ,,'',T
MM,AT,1,  30,1,1,,'Teil-Identnummer'                  ,,'',T
MM,AT,1,  60,1,1,,'Position X-Koordinate'             ,,'mm',Z
MM,AT,1,  70,1,1,,'Position Y-Koordinate'             ,,'mm',Z
MM,AT,1,  80,1,1,,'Abmessung in X'                    ,,'mm',Z
MM,AT,1,  90,1,1,,'Abmessung in Y'                    ,,'mm',Z
MM,AT,1, 100,1,1,,'Winkellage'                        ,,'deg',Z
MM,AT,1, 150,1,1,,'X-Koordinate Schwerpunkt'          ,,'mm',Z
MM,AT,1, 160,1,1,,'Y-Koordinate Schwerpunkt'          ,,'mm',Z
MM,AT,1, 190,1,1,,'Entnahmenummer'                    ,,'',Z
MM,AT,1, 200,1,1,,'Referenzteil'                      ,,'',Z
MM,AT,1, 210,1,1,,'Name der PartUnloadData-Tabelle'   ,,'',T
MM,AT,1, 220,1,1,,'Name der PartPalettData-Tabelle'   ,,'',T
MM,AT,1, 240,1,1,,'Klassifizierung'                   ,,'',Z
MM,AT,1, 250,1,1,,'reserviert'                        ,,'',T
MM,AT,1, 320,1,1,,'Part Type Index'                   ,,'',Z
MM,AT,1, 330,1,1,,'Mirrored At Y'                     ,,'Bool',Z
MM,AT,1, 360,1,1,,'LabelGroupID'                      ,,'',Z
MM,AT,1, 500,1,1,,'TRUMPF-Kennung'                    ,,'',Z
C
ZA,DA,{{POS_COUNT}}
{{POS_ROWS}}
C
ENDE_PARTS_IN_PROGRAM_POS
C
BEGIN_MICROJOINT
C
ZA,MM,17
MM,AT,1,  10,1,1,,'Tabellenidentifikator'             ,,'',T
MM,AT,1, 100,1,1,,'programmierte Microjoints aktiv'   ,,'Bool',Z
MM,AT,1, 110,1,1,,'automatische Microjoints aktiv'    ,,'Bool',Z
MM,AT,1, 120,1,1,,'Microjointbreite kleine Kontur'    ,,'mm',Z
MM,AT,1, 130,1,1,,'Microjointbreite mittlere Kontur'  ,,'mm',Z
MM,AT,1, 140,1,1,,'Microjointbreite grosse Kontur'    ,,'mm',Z
MM,AT,1, 150,1,1,,'Konturausdehn. min X auto. MJ'     ,,'mm',Z
MM,AT,1, 160,1,1,,'Konturausdehn. max X autom. MJ'    ,,'mm',Z
MM,AT,1, 170,1,1,,'Konturausdehn. min Y autom. MJ'    ,,'mm',Z
MM,AT,1, 180,1,1,,'Konturausdehn. max Y autom. MJ'    ,,'mm',Z
MM,AT,1, 190,1,1,,'Einstechart nach Microjoint'       ,,'',Z
MM,AT,1, 270,1,1,,'AutomaticNanojointActive'          ,,'Bool',Z
MM,AT,1, 280,1,1,,'NanoJointProgramActive'            ,,'Bool',Z
MM,AT,1, 290,1,1,,'NanoJointStabilityLargeContour'    ,,'',Z
MM,AT,1, 300,1,1,,'NanoJointStabilityMediumContour'   ,,'',Z
MM,AT,1, 310,1,1,,'NanoJointStabilitySmallContour'    ,,'',Z
MM,AT,1, 500,1,1,,'TRUMPF-Kennung'                    ,,'',Z
C
ZA,DA,1
DA,'MIJO-1',0,0,0.50,0.50,0.50,-1.00,-1.00,-1.00,-1.00,11,0,0,0,0,0,1
C
ENDE_MICROJOINT
C
BEGIN_LEAD_IN
C
ZA,MM,28
MM,AT,1,  10,1,1,,'Tabellenname'                      ,,'',T
MM,AT,1,  20,1,1,,'Strategie kleine Kontur'           ,,'',Z
MM,AT,1,  30,1,1,,'Strategie mittlere Kontur'         ,,'',Z
MM,AT,1,  40,1,1,,'Strategie grosse Kontur'           ,,'',Z
MM,AT,1,  50,1,1,,'Einstechart kleine Kontur'         ,,'',Z
MM,AT,1,  60,1,1,,'Einstechart mittlere Kontur'       ,,'',Z
MM,AT,1,  70,1,1,,'Einstechart grosse Kontur'         ,,'',Z
MM,AT,1,  80,1,1,,'Anfahrmethode kleine Kontur'       ,,'',Z
MM,AT,1,  90,1,1,,'Anfahrmethode mittlere Kontur'     ,,'',Z
MM,AT,1, 100,1,1,,'Anfahrmethode grosse Kontur'       ,,'',Z
MM,AT,1, 110,1,1,,'Anfahrschneidart kleine Kontur'    ,,'',Z
MM,AT,1, 120,1,1,,'Anfahrschneidart mittlere Kontur'  ,,'',Z
MM,AT,1, 130,1,1,,'Anfahrschneidart grosse Kontur'    ,,'',Z
MM,AT,1, 140,1,1,,'Abdampfart kleine Kontur'          ,,'',Z
MM,AT,1, 150,1,1,,'Abdampfart mittlere Kontur'        ,,'',Z
MM,AT,1, 160,1,1,,'Abdampfart grosse Kontur'          ,,'',Z
MM,AT,1, 170,1,1,,'Geradenlaenge kleine Kontur'       ,,'mm',Z
MM,AT,1, 180,1,1,,'Geradenlaenge mittlere Kontur'     ,,'mm',Z
MM,AT,1, 190,1,1,,'Geradenlaenge grosse Kontur'       ,,'mm',Z
MM,AT,1, 200,1,1,,'Bogenradius kleine Kontur'         ,,'mm',Z
MM,AT,1, 210,1,1,,'Bogenradius mittlere Kontur'       ,,'mm',Z
MM,AT,1, 220,1,1,,'Bogenradius grosse Kontur'         ,,'mm',Z
MM,AT,1, 230,1,1,,'Bogenwinkel kleine Kontur'         ,,'deg',Z
MM,AT,1, 240,1,1,,'Bogenwinkel mittlere Kontur'       ,,'deg',Z
MM,AT,1, 250,1,1,,'Bogenwinkel grosse Kontur'         ,,'deg',Z
MM,AT,1, 260,1,1,,'Vorschnittlaenge kleine Kontur'    ,,'mm',Z
MM,AT,1, 270,1,1,,'Vorschnittlaenge mittlere Kontur'  ,,'mm',Z
MM,AT,1, 280,1,1,,'Vorschnittlaenge grosse Kontur'    ,,'mm',Z
C
ZA,DA,1
DA,'LI-1',2,2,2,11,11,10,1,1,9,310,210,110,0,0,0,1.20,1.20,2.30,0.50,0.50,0.80,
* 90.00,90.00,90.00,0.00,0.00,0.00
C
ENDE_LEAD_IN
C
BEGIN_TOPS_DATA
C
ZA,MM,10
MM,AT,1,  10,1,1,,'LfdNr'                             ,,'',Z
MM,AT,1,  20,1,1,,'Typ'                               ,,'',T
MM,AT,1,  30,1,1,,'Datensatzname'                     ,,'',Z
MM,AT,1,  40,1,1,,'Datensatznr'                       ,,'',Z
MM,AT,1,  50,1,1,,'Beschreibung'                      ,,'',T
MM,AT,1,  60,1,1,,'Datentyp'                          ,,'',T
MM,AT,1,  70,1,1,,'physik. Einheit'                   ,,'',T
MM,AT,1,  80,1,1,,'Wert'                              ,,'',T
MM,AT,1,  90,1,1,,'Referenzstueckliste'               ,,'',T
MM,AT,1, 100,1,1,,'Referenzdatensatz'                 ,,'',Z
C
ZA,DA,45
DA,1,'INTERNAL_DATA',120,1,'','T','','{{THICK2}}','',0
DA,2,'INTERNAL_DATA',320,1,'','T','','*','',0
DA,3,'INTERNAL_DATA',690,1,'','T','','','',0
DA,4,'INTERNAL_DATA',200,1,'','T','','ST050MD0-N2S0-30-2','',0
DA,5,'INTERNAL_DATA',210,1,'','T','','KOMPLETNI','',0
DA,6,'INTERNAL_DATA',220,1,'','T','','REDUKOVANE','',0
DA,7,'INTERNAL_DATA',230,1,'','T','','VELKY','',0
DA,8,'INTERNAL_DATA',200,2,'','T','','ST050MD0-N2S0-30-2','',0
DA,9,'INTERNAL_DATA',210,2,'','T','','KOMPLETNI','',0
DA,10,'INTERNAL_DATA',220,2,'','T','','NORMALNI','',0
DA,11,'INTERNAL_DATA',230,2,'','T','','VELKY','',0
DA,12,'INTERNAL_DATA',103,1,'','T','','{{TOTAL_HMS}}','',0
DA,13,'INTERNAL_DATA',102,1,'','T','','','',0
DA,14,'INTERNAL_DATA',101,1,'','T','','{{TOTAL_HMS}}','',0
DA,15,'INTERNAL_DATA',860,1,'','Z','','Trumpf.TruTops.Zelos V4.0.5','',0
DA,16,'INTERNAL_DATA',280,1,'','Z','mm','{{CUT_LEN_TOTAL}}','',0
DA,17,'INTERNAL_DATA',650,1,'','T','','TruLaser 3060 (L66)','',0
DA,18,'INTERNAL_DATA',290,1,'','T','','TAFEL.taf','',0
DA,19,'INTERNAL_DATA',550,1,'','T','','bez','',0
DA,20,'INTERNAL_DATA',600,1,'','T','','BMP','',0
DA,21,'INTERNAL_DATA',610,1,'','T','','BMP','',0
DA,22,'INTERNAL_DATA',660,1,'','T','','cz','',0
DA,23,'INTERNAL_DATA',420,1,'','T','','{{PART_ID}}','',0
DA,24,'INTERNAL_DATA',430,1,'','T','','','',0
DA,25,'INTERNAL_DATA',720,1,'','T','','','PARTS_IN_PROGRAM',240
DA,26,'INTERNAL_DATA',350,1,'','T','','{{QTY_P}}','PARTS_IN_PROGRAM',240
DA,27,'INTERNAL_DATA',571,1,'','T','','{{PART_TIME_MIN2}} min','PARTS_IN_PROGRAM',240
DA,28,'INTERNAL_DATA',570,1,'','T','','{{PART_HMS}}',
* 'PARTS_IN_PROGRAM',240
DA,29,'INTERNAL_DATA',620,1,'','Z','','{{AREA}}','PARTS_IN_PROGRAM',240
DA,30,'INTERNAL_DATA',340,1,'','Z','','{{N_CONTOURS}}','PARTS_IN_PROGRAM',240
DA,31,'INTERNAL_DATA',370,1,'','T','','{{PART_MS}}','PARTS_IN_PROGRAM',240
DA,32,'INTERNAL_DATA',330,1,'','Z','mm','{{PART_CUT_LEN}}','PARTS_IN_PROGRAM',240
DA,33,'INTERNAL_DATA',360,1,'','T','','{{SP_RANGE}}','PARTS_IN_PROGRAM',240
DA,34,'INTERNAL_DATA',420,1,'','T','','','',0
DA,35,'INTERNAL_DATA',430,1,'','T','','','',0
DA,36,'INTERNAL_DATA',720,0,'','T','','','PARTS_IN_PROGRAM',240
DA,37,'INTERNAL_DATA',311,1,'','T','','VZDALENOST OPERNYCH LIST:','',0
DA,38,'INTERNAL_DATA',310,1,'','T','','67 mm','',0
DA,39,'INTERNAL_DATA',312,1,'','T','','Standardni stroj, kazde druhe nastaveni',
* '',0
DA,40,'INTERNAL_DATA',313,1,'','T','','38 mm','',0
DA,41,'INTERNAL_DATA',440,1,'','Z','','{{REMNANT_S}}','',0
DA,42,'INTERNAL_DATA',640,1,'','Z','mm','{{SHEET_X2}}','',0
DA,43,'INTERNAL_DATA',641,1,'','Z','mm','{{USED_Y2}}','',0
DA,44,'INTERNAL_DATA',450,1,'','T','',
* 'Obrysy naprogramovany s drahovou korekci!','',0
DA,45,'INTERNAL_DATA',590,1,'','T','','nenastaveno','',0
C
ENDE_TOPS_DATA
C
BEGIN_PROGRAMM
C
ZA,MM,7
MM,AT,1,  10,1,1,,'Programmnummer'                    ,,'',T
MM,AT,1,  20,1,1,,'Programmtyp'                       ,,'',T
MM,AT,1,  30,1,1,,'Bemerkung'                         ,,'',T
MM,AT,1,  40,1,1,,'Bearbeitungszeit'                  ,,'min',Z
MM,AT,1,  50,1,1,,'Dateityp'                          ,,'',T
MM,AT,1,  60,1,1,,'IncreasingRecordNumberFlag'        ,,'Bool',Z
MM,AT,1,  70,1,1,,'PartTypeIndex'                     ,,'',Z
C
{{PROGRAMM_DATA}}
C
ENDE_PROGRAMM
C
BEGIN_CONSUMPTION_TIMES
C
ZA,MM,10
MM,AT,1,  10,1,1,,'ConsumptionGroup'                  ,,'',Z
MM,AT,1,  20,1,1,,'GasType'                           ,,'',Z
MM,AT,1,  30,1,1,,'OnTime'                            ,,'s',Z
MM,AT,1,  40,1,1,,'PartTypeIndex'                     ,,'',Z
MM,AT,1,  50,1,1,,'NozzleDiameter'                    ,,'mm',Z
MM,AT,1,  60,1,1,,'GasPressure'                       ,,'bar',Z
MM,AT,1,  70,1,1,,'LaserPower'                        ,,'W',Z
MM,AT,1,  90,1,1,,'GasVolumeInLiters'                 ,,'',Z
MM,AT,1, 100,1,1,,'PowerConsumption'                  ,,'W',Z
MM,AT,1, 110,1,1,,'ProgramSection'                    ,,'',Z
C
ZA,DA,{{CONSUMPTION_N}}
{{CONSUMPTION_ROWS}}C
ENDE_CONSUMPTION_TIMES
C
ED
C