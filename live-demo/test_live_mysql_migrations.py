"""Pure reviewed-file/plan checks only; NO DB connection or database double."""
import unittest
from live_mysql_migrations import REVIEWED,MigrationBlocked,pending_plan,reviewed_statements
class ReviewedPlanTests(unittest.TestCase):
 def schema(self,names=()):return {'tables':[{'TABLE_NAME':n} for n in names],'live_columns':[],'live_indexes':[]}
 def test_exact_reviewed_files_and_expected_statement_counts(self):
  for name,count in [('002_live_memory.sql',2),('003_live_memory_retention.sql',3),('004_live_semantic.sql',2),('005_visual_observation_fields.sql',1)]:self.assertEqual(len(reviewed_statements(name)),count)
 def test_empty_actual_schema_plans_three_in_order(self):self.assertEqual(pending_plan(self.schema(),{}),list(REVIEWED))
 def test_existing_002_is_not_reapplied(self):self.assertEqual(pending_plan(self.schema(['live_sessions','live_observations']),{}),['003_live_memory_retention.sql','004_live_semantic.sql','005_visual_observation_fields.sql'])
 def test_partial_002_stops(self):
  with self.assertRaises(MigrationBlocked):pending_plan(self.schema(['live_sessions']),{})
 def test_backfill_of_existing_rows_stops(self):
  with self.assertRaises(MigrationBlocked):pending_plan(self.schema(['live_sessions','live_observations']),{'live_sessions':{'rows':1}})
 def test_partial_embedding_schema_stops(self):
  with self.assertRaises(MigrationBlocked):pending_plan(self.schema(['live_embedding_models']),{})
 def test_partial_visual_columns_stop_for_manual_review(self):
  schema=self.schema(['live_sessions','live_observations','live_embedding_models','live_observation_embeddings']);schema['live_columns']=[{'TABLE_NAME':'live_observations','COLUMN_NAME':'scene_description'}]
  with self.assertRaises(MigrationBlocked):pending_plan(schema,{})
if __name__=='__main__':unittest.main()
