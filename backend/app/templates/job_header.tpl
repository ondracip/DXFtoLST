BD
SET_METRIC
C
BEGIN_FERTIGUNG_AUFTRAG_TMP
C
ZA,MM,8
MM,AT,1,  10,1,1,,'Jobname'                           ,,'',T
MM,AT,1,  20,1,1,,'FertAuftrBez'                      ,,'',T
MM,AT,1,  30,1,1,,'FertStatus'                        ,,'',T
MM,AT,1,  40,1,1,,'Programmname'                      ,,'',T
MM,AT,1,  50,1,1,,'SollAnzahl'                        ,,'',Z
MM,AT,1, 150,1,1,,'Blockende'                         ,,'',Z
MM,AT,1, 170,1,1,,'LAMGruppe Versorgung'              ,,'',Z
MM,AT,1, 180,1,1,,'LAMGruppe Entsorgung'              ,,'',Z
C
ZA,DA,1
DA,'{{JOB}}','{{JOB}}_01','9','{{PROGNAME}}',{{REPEATS}},1,1,1
C
ENDE_FERTIGUNG_AUFTRAG_TMP
C
BEGIN_PARTORDER_IN_PRODORDER
C
ZA,MM,5
MM,AT,1,  10,1,1,,'LfdNummerTeil'                     ,,'',Z
MM,AT,1,  20,1,1,,'FertAuftrBez'                      ,,'',T
MM,AT,1,  30,1,1,,'TeileIdentNr'                      ,,'',T
MM,AT,1,  40,1,1,,'Auftragsname'                      ,,'',T
MM,AT,1,  50,1,1,,'AGANr'                             ,,'',T
C
ZA,DA,1
DA,1,'{{JOB}}_01','{{PART_ID}}','{{JOB}}_{{PART_ID}}','0020'
C
ENDE_PARTORDER_IN_PRODORDER
C
ED
C