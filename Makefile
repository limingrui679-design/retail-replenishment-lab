PYTHON ?= python3

.PHONY: verify
verify:
	$(PYTHON) -m tools.cohort_transfer.audit
	$(PYTHON) -m tools.store_quotas.audit
	$(PYTHON) -m tools.store_quotas.edits
	$(PYTHON) -m tools.store_quotas.history
	$(PYTHON) -m unittest discover -s tests
	$(PYTHON) tools/tie_sensitivity/audit.py --check
	$(PYTHON) -m replenishment.prepare
	$(PYTHON) -m replenishment.backtest
	$(PYTHON) -m replenishment.inventory
	$(PYTHON) -m replenishment.verify
	$(PYTHON) -m replenishment.stock_audit
	$(PYTHON) -m replenishment.lead_time
	$(PYTHON) -m replenishment.lead_audit
	$(PYTHON) -m replenishment.policy_transfer | diff - site/decision-audit.csv
