.PHONY: test demo clean validate contract snapshots cache query openapi v11

test:
	python -m unittest discover -s tests -v

demo:
	python run_demo.py

validate:
	python -m src.traceable_copilot.cli --cases-dir data/cases --out-dir outputs

contract:
	python -m src.traceable_copilot.devtools_v11 contract-audit --outputs outputs --out outputs/result_contract_audit_v11.json

snapshots:
	python -m src.traceable_copilot.devtools_v11 snapshots --outputs outputs --out outputs/golden_snapshot_manifest_v11.json

cache:
	python -m src.traceable_copilot.devtools_v11 cache-index --outputs outputs --out outputs/persistent_review_cache_index_v11.json

query:
	python -m src.traceable_copilot.devtools_v11 trace-query --outputs outputs --query "priority=P1" --limit 10

openapi:
	python -m src.traceable_copilot.devtools_v11 openapi --out outputs/openapi_contract_v11.json

v11: demo contract snapshots cache openapi

clean:
	rm -f outputs/*.json outputs/*.md outputs/*.html outputs/*.xml outputs/*.sarif-like.json outputs/*.csv

reproduce:
	python reproduce.py

reproduce-verify:
	python reproduce.py --verify

benchmark:
	python -m src.traceable_copilot.benchmark_eval
	python -m src.traceable_copilot.faithfulness_eval
