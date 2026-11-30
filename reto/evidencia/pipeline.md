# Pipeline de la fábrica

```mermaid
flowchart LR
  s0["architect<br/>240 s"]:::ok
  s1["qa-unit<br/>934 s"]:::ok
  s2["verify unit<br/>14 s"]:::fail
  s3["developer<br/>663 s"]:::ok
  s4["costs<br/>1046 s"]:::ok
  s5["security<br/>1039 s"]:::ok
  s6["deploy<br/>192 s"]:::ok
  s7["qa-e2e<br/>40 s"]:::ok
  s8["observability<br/>1324 s"]:::ok
  s9["verify unit<br/>9 s"]:::ok
  s10["verify contract<br/>15 s"]:::ok
  s11["verify qa<br/>12 s"]:::fail
  s12["qa-unit<br/>44 s"]:::ok
  s13["verify unit<br/>8 s"]:::ok
  s14["verify contract<br/>15 s"]:::ok
  s15["verify qa<br/>11 s"]:::ok
  s16["verify e2e<br/>7 s"]:::ok
  s17["verify evaluate<br/>5 s"]:::ok
  s18["verify load<br/>6 s"]:::ok
  s19["qa-style<br/>6855 s"]:::ok
  s20["architect<br/>141 s"]:::ok
  s21["security<br/>99 s"]:::ok
  s22["observability<br/>55 s"]:::ok
  s23["qa-unit<br/>49 s"]:::ok
  s24["verify unit<br/>8 s"]:::ok
  s25["verify contract<br/>14 s"]:::ok
  s26["verify qa<br/>10 s"]:::ok
  s27["verify e2e<br/>6 s"]:::ok
  s28["verify evaluate<br/>5 s"]:::ok
  s29["verify load<br/>5 s"]:::ok
  s30["qa-style<br/>57 s"]:::ok
  s31["verify production<br/>775 s"]:::fail
  s0 --> s1
  s1 --> s2
  s2 --> s3
  s3 --> s4
  s4 --> s5
  s4 --> s6
  s4 --> s7
  s5 --> s8
  s6 --> s8
  s7 --> s8
  s8 --> s9
  s9 --> s10
  s10 --> s11
  s11 --> s12
  s12 --> s13
  s13 --> s14
  s14 --> s15
  s15 --> s16
  s16 --> s17
  s17 --> s18
  s18 --> s19
  s19 --> s20
  s19 --> s21
  s19 --> s22
  s19 --> s23
  s20 --> s24
  s21 --> s24
  s22 --> s24
  s23 --> s24
  s24 --> s25
  s25 --> s26
  s26 --> s27
  s27 --> s28
  s28 --> s29
  s29 --> s30
  s30 --> s31
  classDef ok fill:#d4f4dd,stroke:#1e7b3a
  classDef fail fill:#fde2e2,stroke:#a12a2a
```

| # | Paso | Resultado | Segundos |
| --- | --- | --- | --- |
| 1 | architect | pasó | 240 |
| 2 | qa-unit | pasó | 934 |
| 3 | verify unit | falló | 14 |
| 4 | developer | pasó | 663 |
| 5 | costs | pasó | 1046 |
| 6 | security | pasó | 1039 |
| 7 | deploy | pasó | 192 |
| 8 | qa-e2e | pasó | 40 |
| 9 | observability | pasó | 1324 |
| 10 | verify unit | pasó | 9 |
| 11 | verify contract | pasó | 15 |
| 12 | verify qa | falló | 12 |
| 13 | qa-unit | pasó | 44 |
| 14 | verify unit | pasó | 8 |
| 15 | verify contract | pasó | 15 |
| 16 | verify qa | pasó | 11 |
| 17 | verify e2e | pasó | 7 |
| 18 | verify evaluate | pasó | 5 |
| 19 | verify load | pasó | 6 |
| 20 | qa-style | pasó | 6855 |
| 21 | architect | pasó | 141 |
| 22 | security | pasó | 99 |
| 23 | observability | pasó | 55 |
| 24 | qa-unit | pasó | 49 |
| 25 | verify unit | pasó | 8 |
| 26 | verify contract | pasó | 14 |
| 27 | verify qa | pasó | 10 |
| 28 | verify e2e | pasó | 6 |
| 29 | verify evaluate | pasó | 5 |
| 30 | verify load | pasó | 5 |
| 31 | qa-style | pasó | 57 |
| 32 | verify production | falló | 775 |
