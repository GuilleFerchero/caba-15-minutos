# Benchmark de fuentes de POI — CABA

- Fecha: 2026-12-08
- Overture: release `2026-11-18.0`, confianza >= 0.6
- BBox: (-34.705, -58.535, -34.525, -58.335)
- Matching: 50 m OSM/Overture, 100 m OSM/BA Data, similitud >= 0.5

## OSM actual
| categoria | count |
| --- | --- |
| gastronomia | 6070 |
| comercios | 4427 |
| educacion | 3072 |
| espacios_verdes | 1985 |
| oficinas_publicas | 627 |
| transporte | 519 |
| salud | 399 |

## Overture Places
| categoria | count |
| --- | --- |
| otros | 18543 |
| comercios | 13982 |
| gastronomia | 9145 |
| educacion | 3142 |
| salud | 2978 |
| transporte | 2265 |
| oficinas_publicas | 2050 |
| espacios_verdes | 417 |

### Top categorías Overture
| top_category | basic_category | count |
| --- | --- | --- |
| food_and_drink | restaurant | 4359 |
| shopping | fashion_and_apparel_store | 4012 |
| lifestyle_services | personal_or_beauty_service | 2245 |
| shopping | food_and_beverage_store | 2015 |
| food_and_drink | casual_eatery | 1725 |
| shopping | hardware_home_and_garden_store | 1535 |
| food_and_drink | bar | 1205 |
| lodging | hotel | 1027 |
| travel_and_transportation | automotive_service | 1018 |
| nan | nan | 941 |
| sports_and_recreation | gym | 933 |
| food_and_drink | coffee_shop | 872 |
| education | place_of_learning | 842 |
| services_and_business | real_estate_service | 841 |
| shopping | books_music_and_video_store | 781 |
| shopping | shopping | 769 |
| health_care | dental_clinic | 762 |
| community_and_government | social_or_community_service | 717 |
| education | education | 715 |
| services_and_business | bank_or_credit_union | 652 |
| cultural_and_historic | christian_place_of_worship | 639 |
| services_and_business | event_or_party_service | 628 |
| shopping | electronics_store | 576 |
| services_and_business | home_service | 565 |
| shopping | pharmacy_and_drug_store | 526 |

## BA Data
| dataset | categoria | subtipo | count | recurso |
| --- | --- | --- | --- | --- |
| hospitales | salud | hospital | 36 | Hospitales (GEOJSON) |
| centros-salud-privados | salud | centro_privado | 65 | Centros de Salud Privados (CSV) |
| farmacias | salud | farmacia | 1240 | Farmacias (GEOJSON) |
| establecimientos-educativos | educacion | establecimiento | 2746 | Establecimientos Educativos (GEOJSON) |
| espacios-verdes | espacios_verdes | publico | 2176 | Espacios Verdes Públicos (GEOJSON) |
| subte-estaciones | transporte | subte | 90 | Estaciones de Subte (GeoJSON) |
| oferta-establecimientos-gastronomicos | gastronomia | registro | 2823 | Oferta gastronómica (GeoJSON) |
| comisarias-policia-ciudad | oficinas_publicas | comisaria | 75 | Comisarías Policía de la Ciudad (GEOJSON) |

## Solapamiento
| categoria | fuente_a | fuente_b | n_a | n_b | matched | a_solo | b_solo | tasa_a | tasa_b | comparabilidad |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gastronomia | OSM | Overture | 6070 | 9145 | 2146 | 3924 | 7039 | 0.354 | 0.23 | parcial |
| comercios | OSM | Overture | 4427 | 13982 | 501 | 3926 | 13468 | 0.113 | 0.037 | parcial |
| educacion | OSM | Overture | 3072 | 3142 | 963 | 2109 | 2247 | 0.313 | 0.285 | parcial |
| salud | OSM | Overture | 399 | 2978 | 171 | 228 | 2791 | 0.429 | 0.063 | parcial |
| salud | OSM | BA Data hospitales + privados | 399 | 101 | 80 | 319 | 25 | 0.201 | 0.752 | parcial |
| educacion | OSM | BA Data educación | 3072 | 2746 | 1756 | 1316 | 1019 | 0.572 | 0.629 | parcial |
| gastronomia | OSM | BA Data gastronomía | 6070 | 2823 | 528 | 5542 | 2312 | 0.087 | 0.181 | parcial |
| espacios_verdes | OSM | BA Data espacios verdes | 1985 | 2176 | 994 | 991 | 1259 | 0.501 | 0.421 | parcial |

## Muestras para revisión manual
| categoria | fuente | nombre | lat | lon | google_maps |
| --- | --- | --- | --- | --- | --- |
| gastronomia | OSM | Restaurant Museo Evita | -34.58058 | -58.414941 | https://www.google.com/maps/search/?api=1&query=-34.5805799,-58.4149412 |
| gastronomia | OSM | bule-bar | -34.639507 | -58.505721 | https://www.google.com/maps/search/?api=1&query=-34.6395072,-58.5057209 |
| gastronomia | OSM | Dulce Hora | -34.634221 | -58.524159 | https://www.google.com/maps/search/?api=1&query=-34.6342214,-58.5241588 |
| gastronomia | OSM | Meridiano 58 | -34.588161 | -58.429126 | https://www.google.com/maps/search/?api=1&query=-34.5881611,-58.4291263 |
| gastronomia | OSM | Ugi's | -34.604569 | -58.380757 | https://www.google.com/maps/search/?api=1&query=-34.6045694,-58.3807571 |
| gastronomia | OSM | Costumbres Argentinas | -34.608869 | -58.382102 | https://www.google.com/maps/search/?api=1&query=-34.608869,-58.3821024 |
| gastronomia | OSM | Cantón | -34.585816 | -58.425241 | https://www.google.com/maps/search/?api=1&query=-34.5858161,-58.4252413 |
| gastronomia | OSM | Rotisería | -34.61369 | -58.416243 | https://www.google.com/maps/search/?api=1&query=-34.61369,-58.4162428 |
| gastronomia | OSM | Alberdi Minutas | -34.629253 | -58.455728 | https://www.google.com/maps/search/?api=1&query=-34.6292529,-58.455728 |
| gastronomia | OSM | Estrompis | -34.610439 | -58.358684 | https://www.google.com/maps/search/?api=1&query=-34.6104391,-58.3586839 |
| gastronomia | OSM | nan | -34.611778 | -58.358335 | https://www.google.com/maps/search/?api=1&query=-34.6117784,-58.3583347 |
| gastronomia | OSM | ParriVIP | -34.609887 | -58.358884 | https://www.google.com/maps/search/?api=1&query=-34.6098866,-58.3588839 |
| gastronomia | OSM | El Rey | -34.609114 | -58.359148 | https://www.google.com/maps/search/?api=1&query=-34.6091137,-58.3591483 |
| gastronomia | OSM | El Chapulín | -34.608843 | -58.359243 | https://www.google.com/maps/search/?api=1&query=-34.6088431,-58.3592432 |
| gastronomia | OSM | Corriendo la Vaca | -34.607797 | -58.359609 | https://www.google.com/maps/search/?api=1&query=-34.6077967,-58.3596094 |
| gastronomia | Overture | DON BOTTY | -34.65455 | -58.38074 | https://www.google.com/maps/search/?api=1&query=-34.65455,-58.38074 |
| gastronomia | Overture | Pizzería California | -34.64868 | -58.381128 | https://www.google.com/maps/search/?api=1&query=-34.64868031,-58.38112804 |
| gastronomia | Overture | Kiosko | -34.656839 | -58.388198 | https://www.google.com/maps/search/?api=1&query=-34.65683865,-58.38819805 |
| gastronomia | Overture | La Nueva Fonda | -34.65405 | -58.39181 | https://www.google.com/maps/search/?api=1&query=-34.65405,-58.39181 |
| gastronomia | Overture | Alvarado barracas | -34.648327 | -58.3922 | https://www.google.com/maps/search/?api=1&query=-34.6483273,-58.3922002 |
| gastronomia | Overture | Salon Lider Ok | -34.64467 | -58.3913 | https://www.google.com/maps/search/?api=1&query=-34.64467,-58.3913 |
| gastronomia | Overture | Las Dos Flautitas | -34.642738 | -58.388191 | https://www.google.com/maps/search/?api=1&query=-34.64273786,-58.38819071 |
| gastronomia | Overture | Campo Brandsen | -34.639555 | -58.388545 | https://www.google.com/maps/search/?api=1&query=-34.639554755736,-58.388545338019 |
| gastronomia | Overture | Panadería La Pituca | -34.652427 | -58.386247 | https://www.google.com/maps/search/?api=1&query=-34.65242684,-58.38624722 |
| gastronomia | Overture | El Buen Gusto | -34.648182 | -58.384332 | https://www.google.com/maps/search/?api=1&query=-34.64818247,-58.384332 |
| gastronomia | Overture | el Huarique | -34.632673 | -58.385241 | https://www.google.com/maps/search/?api=1&query=-34.63267262,-58.38524143 |
| gastronomia | Overture | Cafeteria De La FERIA | -34.63158 | -58.387161 | https://www.google.com/maps/search/?api=1&query=-34.63157950000001,-58.387160900000005 |
| gastronomia | Overture | Casa de Comidas Isa | -34.628806 | -58.387089 | https://www.google.com/maps/search/?api=1&query=-34.6288056,-58.38708892 |
| gastronomia | Overture | The Bohemians srl | -34.628987 | -58.382256 | https://www.google.com/maps/search/?api=1&query=-34.62898674,-58.38225621 |
| gastronomia | Overture | Chupi Chupi | -34.628975 | -58.382665 | https://www.google.com/maps/search/?api=1&query=-34.62897451299512,-58.382664570668226 |
| comercios | OSM | Coto | -34.638106 | -58.502941 | https://www.google.com/maps/search/?api=1&query=-34.6381065,-58.5029413 |
| comercios | OSM | Las Violetas | -34.638827 | -58.502658 | https://www.google.com/maps/search/?api=1&query=-34.6388268,-58.502658 |
| comercios | OSM | Dulce Hora | -34.634221 | -58.524159 | https://www.google.com/maps/search/?api=1&query=-34.6342214,-58.5241588 |
| comercios | OSM | Costumbres Argentinas | -34.608869 | -58.382102 | https://www.google.com/maps/search/?api=1&query=-34.608869,-58.3821024 |
| comercios | OSM | nan | -34.586042 | -58.425876 | https://www.google.com/maps/search/?api=1&query=-34.5860418,-58.425876 |
| comercios | OSM | Dos Escudos | -34.626055 | -58.434468 | https://www.google.com/maps/search/?api=1&query=-34.6260548,-58.4344677 |
| comercios | OSM | Zoo Recuerdos Shop | -34.580642 | -58.4182 | https://www.google.com/maps/search/?api=1&query=-34.5806416,-58.4181996 |
| comercios | OSM | Martínez Zulma Cristina | -34.619239 | -58.378618 | https://www.google.com/maps/search/?api=1&query=-34.6192392,-58.378618 |
| comercios | OSM | Naiman Mario Sebastian | -34.618902 | -58.378621 | https://www.google.com/maps/search/?api=1&query=-34.6189019,-58.3786214 |
| comercios | OSM | Tendy | -34.643795 | -58.496464 | https://www.google.com/maps/search/?api=1&query=-34.6437951,-58.4964639 |
| comercios | OSM | Carrefour Express | -34.599857 | -58.379807 | https://www.google.com/maps/search/?api=1&query=-34.5998573,-58.3798069 |
| comercios | OSM | Callao | -34.60122 | -58.392838 | https://www.google.com/maps/search/?api=1&query=-34.6012202,-58.3928377 |
| comercios | OSM | Ba 24 Express | -34.599971 | -58.39269 | https://www.google.com/maps/search/?api=1&query=-34.5999714,-58.3926895 |
| comercios | OSM | La Barcelonesa | -34.596891 | -58.396277 | https://www.google.com/maps/search/?api=1&query=-34.5968914,-58.3962767 |
| comercios | OSM | Dia | -34.597082 | -58.394903 | https://www.google.com/maps/search/?api=1&query=-34.5970815,-58.3949035 |
| comercios | Overture | Húsares | -34.65298 | -58.38141 | https://www.google.com/maps/search/?api=1&query=-34.65298,-58.38141 |
| comercios | Overture | Allcon Racing | -34.651557 | -58.379607 | https://www.google.com/maps/search/?api=1&query=-34.65155742,-58.3796067 |
| comercios | Overture | Solution Box | -34.650298 | -58.379405 | https://www.google.com/maps/search/?api=1&query=-34.65029847,-58.37940477 |
| comercios | Overture | Novita Repuestos | -34.649681 | -58.38045 | https://www.google.com/maps/search/?api=1&query=-34.64968101,-58.38044958 |
| comercios | Overture | FGV Estilo | -34.648448 | -58.380734 | https://www.google.com/maps/search/?api=1&query=-34.64844818,-58.38073404 |
| comercios | Overture | Carnicería y Granja San Ramón III | -34.649185 | -58.379455 | https://www.google.com/maps/search/?api=1&query=-34.64918522,-58.37945515 |
| comercios | Overture | Librería KURZ | -34.64907 | -58.378652 | https://www.google.com/maps/search/?api=1&query=-34.64906956,-58.3786519 |
| comercios | Overture | Verduleria y Fruteria Luisito | -34.656292 | -58.386784 | https://www.google.com/maps/search/?api=1&query=-34.656292,-58.3867836 |
| comercios | Overture | CPT Oficina | -34.653191 | -58.387159 | https://www.google.com/maps/search/?api=1&query=-34.65319108,-58.38715866 |
| comercios | Overture | Papelera Iriarte | -34.655467 | -58.388544 | https://www.google.com/maps/search/?api=1&query=-34.65546684,-58.38854353 |
| comercios | Overture | Carniceria Verduleria Diego10 | -34.65399 | -58.38868 | https://www.google.com/maps/search/?api=1&query=-34.65399,-58.38868 |
| comercios | Overture | DIA Argentina | -34.653448 | -58.38897 | https://www.google.com/maps/search/?api=1&query=-34.653447786351485,-58.38896981036614 |
| comercios | Overture | Ema Castellanos | -34.649299 | -58.386833 | https://www.google.com/maps/search/?api=1&query=-34.64929852,-58.3868333 |
| comercios | Overture | Iriarte Verde | -34.648674 | -58.386924 | https://www.google.com/maps/search/?api=1&query=-34.64867376347239,-58.38692406027021 |
| comercios | Overture | Baisur Motor SA | -34.647086 | -58.389851 | https://www.google.com/maps/search/?api=1&query=-34.6470856,-58.38985064 |

## Limitaciones
- OSM y Overture no son verdad terreno: el solapamiento es un proxy.
- Overture incluye duplicados y basura; se filtró por confianza, no se deduplicó.
- BA Data tiene esquemas y vigencias distintas; la comparación es parcial.
- Foursquare OS Places y AllThePlaces no se evaluaron en esta corrida.
- Las licencias deben revisarse antes de publicar datos combinados.