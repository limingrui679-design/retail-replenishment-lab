PYTHON ?= python3

.PHONY: verify
verify:
	$(PYTHON) -m unittest discover -s tests
	$(PYTHON) -m replenishment.prepare
	$(PYTHON) -m replenishment.backtest
	$(PYTHON) -m replenishment.inventory
	$(PYTHON) -m replenishment.verify
	$(PYTHON) -m replenishment.stock_audit
	$(PYTHON) -m replenishment.lead_time
	$(PYTHON) -m replenishment.lead_audit
