"""Reviewed German ability-effect fallbacks for the Champions snapshot.

Each translation is tied to both English Showdown description fields. If the
effect text changes, the importer will no longer silently reuse it.
Names remain governed separately by the localized Showdown table.
"""
from __future__ import annotations

import hashlib
import json


def effect_fingerprint(entry: dict) -> str:
    en = entry["text"]["en"]
    parts = [" ".join((en.get(key) or "").split()) for key in ("desc", "shortDesc")]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


REVIEWED_TRANSLATIONS: dict[str, tuple[str, str]] = {
    'anger-shell': (
        '9ec6fa6c991e323f7787edcb5cd9acc0543fa593ab326b58d81c95cf077e2baf',
        'Fallen die KP auf die Hälfte der maximalen KP oder darunter, steigen Angriff, Spezial-Angriff und Initiative um je 1 Stufe, während Verteidigung und Spezial-Verteidigung um je 1 Stufe sinken.',
    ),
    'aura-break': (
        'd7eca6463da8106c6f76e13e9b3dda6e99467712797d5c385d9978d1afb2bb2c',
        'Solange das Pokémon aktiv ist, kehrt es den Effekt von Dunkelaura und Feenaura um: Die Stärke der betroffenen Attacken wird mit 0,75 multipliziert.',
    ),
    'battle-bond': (
        'e4dbb161242441d320bb7bb2658bcb5807e859f139f6ee4baee7391ce30b07c6',
        'Besiegt Quajutsu mit einer eigenen Attacke ein anderes Pokémon, steigen Angriff, Spezial-Angriff und Initiative um je 1 Stufe. Dieser Effekt ist einmal pro Kampf möglich.',
    ),
    'beads-of-ruin': (
        'acac785134b9eb7c84c11fc7ed78919ecc75f86a21a42b61e1f762f18c4a145d',
        'Multipliziert die Spezial-Verteidigung aller aktiven Pokémon ohne diese Fähigkeit mit 0,75.',
    ),
    'blaze': (
        'e08e1e736dd56674312f4f7da4c6b95a5ba0b4130f1b84af78f1a288f0637743',
        'Hat das Pokémon höchstens 1/3 seiner maximalen KP, wird sein für Feuer-Attacken verwendeter Angriffswert oder Spezial-Angriff mit 1,5 multipliziert.',
    ),
    'cheek-pouch': (
        '7919ff83814518e951371adcef9d1fec37e8ac3597bf8ee6af8047cdded381e5',
        'Regeneriert nach dem Verzehr einer Beere zusätzlich zu deren Effekt 1/3 der maximalen KP.',
    ),
    'commander': (
        '0dda1e480d74fd4e7a15cd0ad917fbff3bcf2785fd3b502f9efd07f9d5a49dce',
        'Befindet sich ein verbündetes Heerashai auf dem Feld, springt Nigiragi in dessen Maul. Heerashais fünf Statuswerte steigen um je 2 Stufen und es kann nicht ausgewechselt werden. Nigiragi kann nicht agieren; gegen es gerichtete Attacken werden auf Heerashai umgeleitet, indirekter Schaden bleibt möglich.',
    ),
    'competitive': (
        '93a5bb547225664461571d30e04554d830f5c2ce25c93a758902196fa9f5c11a',
        'Erhöht den eigenen Spezial-Angriff um 2 Stufen für jeden Statuswert, den ein gegnerisches Pokémon senkt.',
    ),
    'cotton-down': (
        '0edff269c6a4562b3d12fb69ef47b4f8a4f56f37022e67507b901bfeeb3c6e03',
        'Wird das Pokémon getroffen, sinkt die Initiative aller anderen Pokémon auf dem Feld um 1 Stufe.',
    ),
    'damp': (
        '09bcfd00848d692ec5b20fea8c00c76b8682dd0a1d192e6ca7bb0a3c6c759f94',
        'Solange das Pokémon aktiv ist, können Finale, Explosion, Knallkopf, Nebelexplosion und die Fähigkeit Finalschlag keine Wirkung entfalten.',
    ),
    'dauntless-shield': (
        'dd8f2651353cc3a7360da12b2e1b1dc878910af49d0f0d2dd991483dd433d87f',
        'Erhöht beim Einwechseln die Verteidigung um 1 Stufe. Dieser Effekt ist einmal pro Kampf möglich.',
    ),
    'defiant': (
        '2dc779b874b2ee28e759f8ed8b0b9add6faf08c9f82948c3210c33e680cfb332',
        'Erhöht den eigenen Angriff um 2 Stufen für jeden Statuswert, den ein gegnerisches Pokémon senkt.',
    ),
    'disguise': (
        'da52e4b3cdd63e009fd2530169c29ab78fc5fbd1a965240cb76e6365dbf8ceb2',
        'Mimigma fängt mit seinem Kostüm den ersten Treffer ab und verliert stattdessen 1/8 seiner maximalen KP.',
    ),
    'dragons-maw': (
        '77ee7790c296f705d61629cec7b2675e52330c2e1b3542ad65e20cc8e3ebe800',
        'Der für eigene Drachen-Attacken verwendete Angriffswert wird mit 1,5 multipliziert.',
    ),
    'earth-eater': (
        '975a6959ed66708521331ec9dafdc90e717ff034e8fda281bb310173ce7a6759',
        'Verleiht Immunität gegen Boden-Attacken und regeneriert bei einem Treffer durch eine solche Attacke 1/4 der maximalen KP.',
    ),
    'flare-boost': (
        '0672517efd76288014b9b9bbaf0136d2d8ce6577a0a145a7319969d9b3065fb3',
        'Solange das Pokémon verbrannt ist, wird die Stärke seiner speziellen Attacken mit 1,5 multipliziert.',
    ),
    'flower-veil': (
        '92adbc088ac09dd33e410a3e50e1e7b9c96b0b6b04abfbb4662da4f8a10cf338',
        'Schützt Pflanzen-Pokémon auf der eigenen Seite vor Statusproblemen und Statuswertsenkungen durch andere Pokémon.',
    ),
    'fluffy': (
        '317b3209a9ac09513a8080964d29b4251727b3885f1e42c1f5c0a60d0240a43c',
        'Halbiert den erlittenen Schaden von Kontaktattacken, verdoppelt aber den Schaden durch Feuer-Attacken.',
    ),
    'forecast': (
        '03d30d9ef09c71bd1c6263b422e2efa2f137e399f8af72af6e3c73b2f7d5ce2a',
        'Formeo passt seinen Typ an Sonne, Regen oder Schnee an; bei Sandsturm bleibt es vom Typ Normal.',
    ),
    'frisk': (
        'e4bbc2cea302f9a9cd9a43b1d3a7148bd109e2cb726b5ca1681012d62bb693eb',
        'Enthüllt beim Einwechseln die getragenen Items aller gegnerischen Pokémon.',
    ),
    'gale-wings': (
        'ca54f64de00141578e99fef4b59c5b1f4fad871333ef5fb850f7918837a7a847',
        'Erhöht die Priorität eigener Flug-Attacken um 1 Stufe, solange das Pokémon volle KP besitzt.',
    ),
    'gluttony': (
        '7165bc86cb926b65eed6473d12d40c92d5332218d1d20ca96ccc3824d386e96a',
        'Löst Beeren, die normalerweise bei höchstens 1/4 der maximalen KP aktiviert werden, bereits bei höchstens der Hälfte der maximalen KP aus.',
    ),
    'gorilla-tactics': (
        '7295e92aa05860ca9a06df080ce246b0648b02a1192a4560901a144e567c5280',
        'Erhöht den Angriff um den Faktor 1,5, erlaubt aber nur noch den Einsatz der zuerst ausgeführten Attacke.',
    ),
    'guts': (
        'e48493f77dddb71131cc135cf8e6b70195627b7e82943abfbd5edc56be67191e',
        'Erhöht den Angriff um den Faktor 1,5 bei einem primären Statusproblem. Eigene physische Attacken ignorieren die Schadenshalbierung durch Verbrennung.',
    ),
    'hadron-engine': (
        'bfa2b73b301598b53355bad667dbbac7e8c3c198332e0c44fb4bd7cb4f892849',
        'Erzeugt beim Einwechseln ein Elektrofeld. Solange das Elektrofeld aktiv ist, wird der Spezial-Angriff des Pokémon mit 4/3 multipliziert.',
    ),
    'harvest': (
        'ce1c31cb1145deea94f6830db00fe5e129758304cfa163f876709d272a730bbc',
        'Wurde zuletzt eine Beere verbraucht, wird sie am Rundenende mit einer Chance von 50 % wiederhergestellt; bei Sonnenschein beträgt die Chance 100 %.',
    ),
    'healer': (
        '5d927cddd3dcbe5ce59a53d630a1e00083389b6de88dd7ab557fee917aacd4ce',
        'Heilt am Ende jeder Runde mit einer Chance von 50 % das primäre Statusproblem eines Mitstreiters.',
    ),
    'heatproof': (
        '0a733b0c653e44967f21817a05f0c0ed47ceb73805ab49861adb2fa1d725cc87',
        'Bei Feuer-Attacken gegen das Pokémon wird der für die Schadensberechnung verwendete Angriffswert des Angreifers halbiert. Halbiert auch den Verbrennungsschaden.',
    ),
    'hyper-cutter': (
        'd3a455233827e27818e657ff9a81bc3ed59bfa5224cb7db224f71809cba6d513',
        'Verhindert, dass andere Pokémon den Angriff des Pokémon senken.',
    ),
    'ice-face': (
        '26066f57d5a3bf7fb3b2632f803f91b5478d8ea464dd8cce0664c8d8eb7caac5',
        'Kubuin blockiert mit seinem Eiskopf den ersten physischen Treffer und wechselt die Form. Der Eiskopf kann bei Schnee wiederhergestellt werden.',
    ),
    'illuminate': (
        'e8c24988c26a749a85fb30cb8e91464ad68ff4a4fc64633f5fe1853300927f92',
        'Verhindert, dass andere Pokémon die Genauigkeit des Pokémon senken, und ignoriert den Ausweichwert des Ziels.',
    ),
    'infiltrator': (
        '3143359d6a1bdf9a9005db3fa9b030a2fb8a6bd588cb066f5ab6e5b304f1f948',
        'Eigene Attacken umgehen Delegator sowie gegnerische Effekte von Reflektor, Lichtschild, Bodyguard, Weißnebel und Auroraschleier.',
    ),
    'inner-focus': (
        'c4dc882b81c6e4d311d282b7be3ea000997126509f5d678ae27800d923104610',
        'Verhindert Zurückschrecken und schützt vor der Angriffssenkung durch Bedroher.',
    ),
    'intrepid-sword': (
        'e0d345b77c9b30d5309070352a447f208bca25d94f2d904b993bc9352cc7c275',
        'Erhöht beim Einwechseln den Angriff um 1 Stufe. Dieser Effekt ist einmal pro Kampf möglich.',
    ),
    'keen-eye': (
        'e8c24988c26a749a85fb30cb8e91464ad68ff4a4fc64633f5fe1853300927f92',
        'Verhindert, dass andere Pokémon die Genauigkeit des Pokémon senken, und ignoriert den Ausweichwert des Ziels.',
    ),
    'levitate': (
        '75c8b700a86c4d6b06d92d3ffaef8ceb245e848afe65b24428457a03fea410dc',
        'Verleiht Immunität gegen Boden-Attacken. Erdende Effekte wie Erdanziehung, Verwurzler, Katapult und Eisenkugel heben diesen Schutz auf.',
    ),
    'libero': (
        '44bf92b519a19c06e4a21d593f33f3362a6cf3ed7b8064f0bb64f0223846cf02',
        'Wechselt unmittelbar vor dem Einsatz einer Attacke zum Typ dieser Attacke. Der Effekt ist nur einmal pro Einwechseln möglich und nicht während einer Terakristallisierung.',
    ),
    'magician': (
        'c830e8c50c448f094b0d3fb7f3c9ed16a14f96874e1b23d42cf4dc4d33b7f091',
        'Trägt das Pokémon kein Item, stiehlt es mit einer eigenen Schadensattacke das Item des getroffenen Ziels.',
    ),
    'mega-launcher': (
        '9f889d332408842331b489f6a8c4430f258fabfe290326e670defb47fb66fe6b',
        'Verstärkt Aura- und Pulsattacken um 50 %. Heilwoge stellt 3/4 der maximalen KP des Ziels wieder her.',
    ),
    'moody': (
        'cc20bf50f630a10a250e85eb0e80cdf5d23b33e4ec7d8ae6d811909506d23b67',
        'Am Ende jeder Runde steigt ein zufälliger Statuswert um 2 Stufen und ein anderer sinkt um 1 Stufe. Genauigkeit und Ausweichwert sind ausgeschlossen.',
    ),
    'normalize': (
        'ec67555645584f0758eef8698e0dd988929ae63be5f065289f7f8ddb73416899',
        'Eigene Attacken nehmen den Typ Normal an und werden um den Faktor 1,2 verstärkt.',
    ),
    'oblivious': (
        '518724661dd928cb1bbeb0859be4ac8eddb5ae41207b8efc50d73159cfd12d7a',
        'Verhindert Verliebtheit und Verhöhner und schützt vor der Angriffssenkung durch Bedroher.',
    ),
    'orichalcum-pulse': (
        '58399eae95f5f60ec123a7bad2fa384222a47bb5ff75d44a297b89ce9bf82462',
        'Erzeugt beim Einwechseln Sonne. Während Sonnenschein wird der Angriff des Pokémon mit 4/3 multipliziert.',
    ),
    'overcoat': (
        '8b1fcba1a1226780102cd2eaea3346ed484b3e39a4d5997e016d6525ddaa4f67',
        'Schützt vor Sandsturmschaden, Puder-Attacken und den Effekten von Sporenwirt.',
    ),
    'overgrow': (
        '3754724b51afaea4a86e4df4adf024f485704ac1fd255f1650e4c1819dc23ac2',
        'Hat das Pokémon höchstens 1/3 seiner maximalen KP, wird sein für Pflanze-Attacken verwendeter Angriffswert oder Spezial-Angriff mit 1,5 multipliziert.',
    ),
    'pastel-veil': (
        '4114421960631d04c1088014f0e4ff85e915a3db01fff5e2f25ec71a0adb221e',
        'Verhindert Vergiftung beim Pokémon und seinen Mitstreitern. Beim Einwechseln werden vergiftete Mitstreiter geheilt.',
    ),
    'pickpocket': (
        'c759e6f8b75c0ee7f1002811ee7086c5c6cca4cd8bee916114a40780cdf2b3c1',
        'Wird das Pokémon von einer Kontaktattacke getroffen und trägt selbst kein Item, stiehlt es das Item des Angreifers.',
    ),
    'pickup': (
        '435823d97cba76b7cd604f41ce2a76fe89e06f3279912ca236761e547021a043',
        'Trägt das Pokémon kein Item, kann es am Ende der Runde ein Item aufnehmen, das ein angrenzendes Pokémon in dieser Runde verbraucht hat.',
    ),
    'prankster': (
        'ed059fadde51809df8856dc3bce48c0e16a54ef66e901c1f62c57fdadc289c5f',
        'Erhöht die Priorität eigener Status-Attacken um 1 Stufe. Gegnerische Pokémon vom Typ Unlicht sind gegen diese Attacken immun.',
    ),
    'prism-armor': (
        'ac156a7d8300c6d7bb10710fa944973c53d4ed76589e8f26fe1629d7950a423b',
        'Verringert den Schaden sehr effektiver Attacken um 25 %.',
    ),
    'protean': (
        '44bf92b519a19c06e4a21d593f33f3362a6cf3ed7b8064f0bb64f0223846cf02',
        'Wechselt unmittelbar vor dem Einsatz einer Attacke zum Typ dieser Attacke. Der Effekt ist nur einmal pro Einwechseln möglich und nicht während einer Terakristallisierung.',
    ),
    'protosynthesis': (
        '3644a653f56bb5037b59e7a445851a6ea633d2a401777edc430a3137fc16adc9',
        'Bei Sonne oder Verbrauch einer Energiekapsel steigt der höchste Statuswert um 30 %; ist dies die Initiative, steigt sie um 50 %.',
    ),
    'punk-rock': (
        'f873c0092e672fede5e107aa6fc3e4c8892bbb8a63d309c6ecef47a28fb5736b',
        'Verstärkt eigene Schall-Attacken um den Faktor 1,3 und halbiert den durch Schall-Attacken erlittenen Schaden.',
    ),
    'quark-drive': (
        '87bb57f282cf9c44d84367a8a32b69ba05b44b370cabf56a9b7461a21a894b70',
        'Bei Elektrofeld oder Verbrauch einer Energiekapsel steigt der höchste Statuswert um 30 %; ist dies die Initiative, steigt sie um 50 %.',
    ),
    'queenly-majesty': (
        '8cc949b94b2d588bbfa145823854e31a0c366391cec4e3788253b6b3a4d9a32b',
        'Schützt das Pokémon und seine Mitstreiter vor gegnerischen Attacken mit erhöhter Priorität.',
    ),
    'quick-draw': (
        'fb9f60d38b1f3313b48fbfd83e1c787aee99615f867a0b67dac286ec62385d21',
        'Mit einer Chance von 30 % agiert das Pokémon bei Schadensattacken innerhalb der jeweiligen Prioritätsstufe zuerst.',
    ),
    'rattled': (
        '5f13d9d7d7412ae6eea5c1eb6820dde2b85087cc7cecb26a16f9f4867802fc67',
        'Erhöht die Initiative um 1 Stufe, wenn das Pokémon von einer Käfer-, Unlicht- oder Geist-Attacke getroffen oder von Bedroher betroffen wird.',
    ),
    'sand-rush': (
        '57bc6c16499de232ec0676e061eb6b5f15d54217e7d200e1b0e29f6b2da83186',
        'Verdoppelt im Sandsturm die Initiative und schützt vor Sandsturmschaden.',
    ),
    'sand-veil': (
        '0b80c84b80071a4b0b058f5fbfef39fd04657255f5381ddad44aff1b65dd8616',
        'Erhöht im Sandsturm den Ausweichwert auf das 1,25-Fache und schützt vor Sandsturmschaden.',
    ),
    'schooling': (
        '6e412b193c8f7694e8ae5cf4efc3636023621e4cbe17c276666b1564b97ec271',
        'Lusardin nimmt bei mehr als 1/4 seiner maximalen KP und ab Level 20 seine Schwarmform an, andernfalls seine Einzelform.',
    ),
    'scrappy': (
        'c93c59401cd7d20b21274123f61a159a4129cf002c27851a5d52fb1f4a368992',
        'Ermöglicht es, Geist-Pokémon mit Normal- und Kampf-Attacken zu treffen, und schützt vor der Angriffssenkung durch Bedroher.',
    ),
    'shadow-shield': (
        'a32e97823db4ab70252e4d97b8bf0d2e899374f0c351ea2c1324ad82972d69f7',
        'Halbiert den durch Attacken erlittenen Schaden bei vollen KP.',
    ),
    'shadow-tag': (
        '35f738ef1c80357c1ae8b0ed8eba00133510d58e6429ff786a9cceb44e3ca8ed',
        'Verhindert freiwilliges Auswechseln gegnerischer Pokémon, außer sie gehören dem Typ Geist an, tragen eine Wechselhülle oder besitzen ebenfalls diese Fähigkeit.',
    ),
    'sniper': (
        '77a7f662f7890f12beea8f7bbf9971e3bcf78b5f83fc43268dbcb2cf542aa038',
        'Multipliziert den Schaden eigener Volltreffer zusätzlich mit 1,5.',
    ),
    'special-order': (
        '963636a832f5034e2c4c519c3d5797ad4c5757f4af521dd28f46b99aa892631a',
        'Erhöht beim Einwechseln den Spezial-Angriff um 1 Stufe.',
    ),
    'stalwart': (
        '9b80a4ade732852a9e01f53f5f637f4afab8a341eca744515d31dd355f04266f',
        'Eigene Attacken umgehen Delegator und können durch keinen Effekt auf ein anderes Ziel umgeleitet werden.',
    ),
    'stamina': (
        'a2e93300eeeb228aab8e045e2fe4b174414b295a706b54679baef002cc23614a',
        'Erhöht die Verteidigung um 1 Stufe, nachdem das Pokémon durch eine Attacke Schaden erlitten hat.',
    ),
    'steam-engine': (
        'aa77168d741ffe3437918aa90dc1de26b519cd3e9fc88a1d7bf483f1314a58a0',
        'Erhöht die Initiative um 6 Stufen, nachdem das Pokémon durch eine Wasser- oder Feuer-Attacke Schaden erlitten hat.',
    ),
    'stench': (
        'afb3b24f5be21dc261c50298290c12433dd9625120b6438ce1fd0e1430eabf1e',
        'Schadensattacken, die normalerweise keine Chance auf Zurückschrecken haben, erhalten eine Chance von 10 %, das Ziel zurückschrecken zu lassen.',
    ),
    'sticky-hold': (
        '0cb57c6300d18de0a933037c2f9e60fadcd6d3d560842d5a1c36925eda224eb2',
        'Verhindert, dass das Pokémon sein getragenes Item durch eine Attacke oder Fähigkeit eines anderen Pokémon verliert.',
    ),
    'suction-cups': (
        '79e5a2a1dc7a2f3dd807f45e28f392dc2bba4a6b36d83a70f49247a8c6db6567',
        'Verhindert erzwungenes Auswechseln durch gegnerische Attacken oder Items.',
    ),
    'swarm': (
        'f93573f5a29303339339752b6409fc83589f6c979562194c2f73f4424e6a206c',
        'Hat das Pokémon höchstens 1/3 seiner maximalen KP, wird sein für Käfer-Attacken verwendeter Angriffswert oder Spezial-Angriff mit 1,5 multipliziert.',
    ),
    'sweet-veil': (
        '910523614acacd6e0540d9ecba7d0b8ccdce95f05137551cb777e65023b4906a',
        'Verhindert, dass das Pokémon selbst und seine Mitstreiter einschlafen. Bereits schlafende Pokémon wachen dadurch nicht auf.',
    ),
    'sword-of-ruin': (
        '883faec3cab0332930fc7bd2e47538ca5f66c0c45cb6fad4625d9f50d224c303',
        'Multipliziert die Verteidigung aller aktiven Pokémon ohne diese Fähigkeit mit 0,75.',
    ),
    'tablets-of-ruin': (
        'c91fd99062042da2fe484705972e9527c1f7c8bd40dbb97375d40f859b98620e',
        'Multipliziert den Angriff aller aktiven Pokémon ohne diese Fähigkeit mit 0,75.',
    ),
    'tera-shell': (
        '1250352374e932281cbb362c3cc506feeb1584aa4cc9fbbeee26c72fe6c57ac9',
        "Sind Terapagos' KP voll, besitzen gegnerische Schadensattacken eine Typeneffektivität von 0,5, sofern keine natürliche Immunität vorliegt.",
    ),
    'teraform-zero': (
        '58d8028926469b1b0e2d5d2cc5923212ba2fee4e1ae2b716e1eedfad67b4cc71',
        "Bei Terapagos' Terakristallisierung werden Wetter- und Feldeffekte aufgehoben. Dieser Effekt ist einmal pro Kampf möglich.",
    ),
    'thick-fat': (
        '98b3ea3bbd33fe09062e1e73d10fafbc15f812fa65948713d771494f88d5828c',
        'Bei Feuer- und Eis-Attacken gegen das Pokémon wird der für die Schadensberechnung verwendete Angriffswert des Angreifers halbiert.',
    ),
    'torrent': (
        '5bae4dabc9a112938912b485a1564917a8a05554d08d8bc19a8a6452934a0674',
        'Hat das Pokémon höchstens 1/3 seiner maximalen KP, wird sein für Wasser-Attacken verwendeter Angriffswert oder Spezial-Angriff mit 1,5 multipliziert.',
    ),
    'toxic-boost': (
        'b22bbe6ffc08dcd3bdc44dd089660007f90909b0b18e04fd1f5ad04d286ff920',
        'Solange das Pokémon vergiftet ist, wird die Stärke seiner physischen Attacken verdoppelt.',
    ),
    'toxic-chain': (
        'd03193dda2cc912c27546dd955ee42bbb83b401426019ae7931b7bf228802cb7',
        'Eigene Attacken haben eine Chance von 30 %, das Ziel schwer zu vergiften.',
    ),
    'triage': (
        '54c048126fd31011af6d6df9257f31b3b77dbdbe39e8084389a5ce48a97f3702',
        'Erhöht die Priorität eigener heilender Attacken um 3 Stufen.',
    ),
    'unburden': (
        'dc0b453b344b41e89034212673b55f5a252228d1ab8d21c407419077d13efce4',
        'Verdoppelt die Initiative nach Verlust oder Verbrauch des getragenen Items. Der Effekt endet beim Auswechseln, beim Erhalt eines neuen Items oder beim Verlust der Fähigkeit.',
    ),
    'vessel-of-ruin': (
        'dc46fbaef39afc71bba86c7c67161cc157bc88037c80419f08c4452810a43fbd',
        'Multipliziert den Spezial-Angriff aller aktiven Pokémon ohne diese Fähigkeit mit 0,75.',
    ),
    'victory-star': (
        'f4374f73a1a7af042135a928244f1e3bb10a6b7b8164b312356ef32072c45906',
        'Multipliziert die Genauigkeit der Attacken des Pokémon und seiner Mitstreiter mit 1,1.',
    ),
    'water-bubble': (
        '65a8d6197f39bbb424dad0d34b00237437aa65a412c76219cebd89cc0d93f71a',
        'Verdoppelt den für eigene Wasser-Attacken verwendeten Angriffswert, halbiert den für gegnerische Feuer-Attacken verwendeten Angriffswert und verhindert Verbrennungen.',
    ),
    'water-compaction': (
        'bd3af207d706273652a83c8f026efa6c86731757ceead5d68392959a31bdaf1e',
        'Erhöht die Verteidigung um 2 Stufen, wenn das Pokémon durch eine Wasser-Attacke Schaden erleidet.',
    ),
    'weak-armor': (
        'b0644d8e29f41391f2e7320a8d9d9eb525131056e23f0fd79ca4d0ee9e3ec34d',
        'Wird das Pokémon von einer physischen Attacke getroffen, sinkt seine Verteidigung um 1 Stufe und seine Initiative steigt um 2 Stufen.',
    ),
    'well-baked-body': (
        '2a0da1db7139f60781ea2bbedb3ba6b150549c95eac932d13af0b0bada755719',
        'Verleiht Immunität gegen Feuer-Attacken und erhöht bei einem Treffer durch eine solche Attacke die Verteidigung um 2 Stufen.',
    ),
    'wind-power': (
        '39bc612746619ed3b24609208aa306e0ba97e3eafd4d95e3e95ea5405b652b47',
        'Wird das Pokémon von einer Wind-Attacke getroffen oder beginnt auf seiner Seite Rückenwind, erhält es den Lade-Effekt für die nächste Elektro-Attacke.',
    ),
    'wind-rider': (
        'bd9477d5c2eb2dafa8c50660bc77f709b030f7d02175cb1821d3ead993c9ba72',
        'Verleiht Immunität gegen Wind-Attacken. Bei einem Treffer durch eine solche Attacke oder bei Beginn von Rückenwind steigt der Angriff um 1 Stufe.',
    ),
    'zen-mode': (
        'a255018c5e087b298ad2cc0ea381d6e953863793b433721ee95a4ca9895cf4a2',
        'Flampivian wechselt am Rundenende bei höchstens der Hälfte seiner maximalen KP in den Zen-Modus, andernfalls in den Standard-Modus.',
    ),
}


def reviewed_german(api_name: str, entry: dict) -> str | None:
    review = REVIEWED_TRANSLATIONS.get(api_name)
    if review and review[0] == effect_fingerprint(entry):
        return review[1]
    return None
