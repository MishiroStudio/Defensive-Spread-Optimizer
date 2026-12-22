"""Cordy's Lab step 2 regression tests (version 8)."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import import_pokemon_v2 as importer


def fixture():
    form={'pokemon_id':1,'api_name':'bulbasaur','name_en':'Bulbasaur','name_de':'Bisasam','is_default':True,'types':['grass'],'base_stats':dict.fromkeys(importer.STAT_KEY_ORDER,50),'weight_kg':5.0,'abilities':[{'api_name':'overgrow','name_en':'Overgrow','name_de':'Notdünger','is_hidden':False,'slot':1}],'sprites':{'home':'assets/sprites/home/normal/bulbasaur.png','home_shiny':None}}
    base=[{'dex':1,'api_name':'bulbasaur','name_en':'Bulbasaur','name_de':'Bisasam','evolves_from_species_id':None,'forms':[form]}]
    entry={'data':{'num':1,'name':'Bulbasaur','baseStats':dict.fromkeys(importer.STAT_KEY_ORDER,60),'types':['Grass','Poison'],'abilities':{'0':'Overgrow'},'weightkg':6.9},'text':{'en':{'name':'Bulbasaur','baseSpecies':'Bulbasaur'},'de':{'name':'Bisasam','baseSpecies':'Bisasam'},'de_status':{'name':'showdown_de','baseSpecies':'showdown_de'}}}
    ability={'data':{'name':'Overgrow'},'text':{'en':{'name':'Overgrow'},'de':{'name':'Notdünger'},'de_status':{'name':'showdown_de'}}}
    snapshot={'commit':'a'*40,'mod':'champions','tables':{'Pokedex':{'bulbasaur':entry},'Abilities':{'overgrow':ability}}}
    return base,snapshot


class PokemonMigrationTests(unittest.TestCase):
    def test_showdown_priority_and_identity(self):
        base,snapshot=fixture(); previous=copy.deepcopy(base)
        with patch.object(importer,'get_json',side_effect=AssertionError('unexpected network request')):
            result,report=importer.migrate_catalog(base,snapshot)
        self.assertEqual(base,previous)
        form=result[0]['forms'][0]
        self.assertEqual(form['base_stats'],dict.fromkeys(importer.STAT_KEY_ORDER,60))
        self.assertEqual(form['types'],['grass','poison'])
        self.assertEqual(form['weight_kg'],6.9)
        self.assertEqual(form['pokemon_id'],1)
        self.assertEqual(form['sprites'],previous[0]['forms'][0]['sprites'])
        self.assertEqual(report['mapping'],{'bulbasaur':'bulbasaur'})

    def test_missing_german_translation_keeps_existing(self):
        base,snapshot=fixture(); text=snapshot['tables']['Abilities']['overgrow']['text'];text['de']['name']='Overgrow';text['de_status']['name']='english_fallback'
        result,report=importer.migrate_catalog(base,snapshot)
        self.assertEqual(result[0]['forms'][0]['abilities'][0]['name_de'],'Notdünger')
        self.assertTrue(any(x['field']=='ability_name_de' for x in report['fallbacks']))

    def test_missing_or_wrong_dex_is_reported(self):
        base,snapshot=fixture();snapshot['tables']['Pokedex']['bulbasaur']['data']['num']=2
        result,report=importer.migrate_catalog(base,snapshot)
        self.assertEqual(result,base);self.assertEqual(len(report['unmatched']),1)

    def test_aliases(self):
        for api,key in [('maushold-family-of-four','mausholdfour'),('tatsugiri-mega-curly','tatsugiricurlymega'),('tauros-paldea-aqua-breed','taurospaldeaaqua'),('rockruff-own-tempo','rockruffdusk'),('zygarde-10-power-construct','zygarde10')]:
            self.assertEqual(importer.snapshot_id(api),key)

    def test_special_ability_separate_forms(self):
        base,snapshot=fixture();r={'fallbacks':[]};a={'data':{'abilities':{'0':'Aura Break','S':'Power Construct'}}};form={'api_name':'zygarde-10-power-construct','abilities':[]}
        self.assertEqual([x['api_name'] for x in importer.snapshot_abilities(form,a,{}, {},r)],['power-construct'])
        form['api_name']='zygarde-10';self.assertEqual([x['api_name'] for x in importer.snapshot_abilities(form,a,{}, {},r)],['aura-break'])

    def test_no_new_forms_no_network(self):
        base,snapshot=fixture();result,report=importer.migrate_catalog(base,snapshot)
        with patch.object(importer,'get_json',side_effect=AssertionError('unexpected network request')):
            self.assertEqual(importer.discover_new_forms(result,snapshot,report),result)
        self.assertEqual(report['new_forms_added'],[])

    def test_new_form_discovery(self):
        base,snapshot=fixture();new=copy.deepcopy(snapshot['tables']['Pokedex']['bulbasaur']);new['data'].update({'name':'Bulbasaur-Mega','baseSpecies':'Bulbasaur','forme':'Mega'});new['text']['en']['name']='Mega Bulbasaur';new['text']['de']['name']='Mega-Bisasam';snapshot['tables']['Pokedex']['bulbasaurmega']=new
        result,report=importer.migrate_catalog(base,snapshot)
        meta={'id':1,'name':'bulbasaur','varieties':[{'is_default':False,'pokemon':{'name':'bulbasaur-mega','url':'mock'}}]};pdata={'id':100001,'name':'bulbasaur-mega','sprites':{}}
        with patch.object(importer,'get_json',side_effect=[meta,pdata]),patch.object(importer,'download_sprite',return_value=None):
            updated=importer.discover_new_forms(result,snapshot,report)
        self.assertEqual(len(updated[0]['forms']),2); self.assertEqual(updated[0]['forms'][1]['pokemon_id'],100001);self.assertFalse(report['new_forms_unresolved'])

if __name__=='__main__': unittest.main()
