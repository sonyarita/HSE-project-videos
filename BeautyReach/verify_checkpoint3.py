"""Independently verify stored predictions, dataset identity and temporal splits."""
from pathlib import Path
import hashlib
import json
import nbformat
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

root = Path(__file__).resolve().parent
out = root / 'results/checkpoint3'
manifest = json.loads((root / 'data/checkpoint3_manifest.json').read_text())
assert hashlib.sha256((root / 'data/checkpoint3.csv.gz').read_bytes()).hexdigest() == manifest['sample_sha256']
data = pd.read_csv(root / 'data/checkpoint3.csv.gz', keep_default_na=False)
assert len(data) == 37086 and data.video_id.is_unique
for col in ['published_at', 'observed_at_d7', 'observed_at_features']:
    data[col] = pd.to_datetime(data[col], utc=True)
ages = (data.observed_at_d7 - data.published_at).dt.total_seconds() / 3600
assert ages.ge(168).all() and ages.lt(192).all()
members = pd.read_csv(out / 'split_membership.csv.gz')
assert set(members.video_id) == set(data.video_id)
train = data[data.video_id.isin(members.loc[members.final_train, 'video_id'])]
test = data[data.video_id.isin(members.loc[members.test, 'video_id'])]
valid = data[data.video_id.isin(members.loc[members.validation, 'video_id'])]
assert len(train) == 21777 and len(test) == 1449 and len(valid) == 208
assert set(train.channel_id).isdisjoint(test.channel_id)
assert train.observed_at_d7.max() < test.published_at.min()
assert valid.observed_at_d7.max() < pd.Timestamp(manifest['test_start_utc'])
assert train.observed_at_features.max() < pd.Timestamp(manifest['test_start_utc'])
pred = pd.read_csv(out / 'test_predictions_log.csv.gz', keep_default_na=False)
assert set(pred.video_id) == set(test.video_id) and pred.video_id.is_unique
np.testing.assert_array_equal(pred.views_d7, test.set_index('video_id').loc[pred.video_id, 'views_d7'])
results = pd.read_csv(out / 'test_metrics.csv').set_index('model')
for name, row in results.iterrows():
    z = pred[name].to_numpy(float)
    y = pred.views_d7.to_numpy(float)
    assert np.isfinite(z).all()
    np.testing.assert_allclose(np.abs(np.log1p(y) - z).mean(), row.MAE_log, rtol=1e-12)
    positive = y > 0
    mape = 100 * np.mean(np.abs(np.expm1(z[positive]) - y[positive]) / y[positive])
    np.testing.assert_allclose(mape, row.MAPE_nonzero_pct, rtol=1e-12)
    if np.std(z) > 1e-12:
        np.testing.assert_allclose(spearmanr(y, z).statistic, row.Spearman, rtol=1e-12)
val = pd.read_csv(out / 'validation_metrics.csv')
summary = json.loads((out / 'summary.json').read_text())
assert val.sort_values('MAE_log', kind='stable').iloc[0].model == summary['selected_model']
nb = nbformat.read(root / 'ML.ipynb', as_version=4)
for cell in nb.cells:
    if cell.cell_type == 'code':
        assert cell.execution_count is not None
        assert not any(o.output_type == 'error' for o in cell.outputs)
assert any(o.output_type == 'display_data' and 'image/png' in o.data
           for c in nb.cells if c.cell_type == 'code' for o in c.outputs)
print('Verified: sample, d7 windows, splits, all 11 model metrics, selection and executed notebook.')
