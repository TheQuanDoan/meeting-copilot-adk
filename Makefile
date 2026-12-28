.PHONY: install test eval web deploy-cloud-run deploy-agent-engine tf-validate

install:
	pip install -e ".[dev]"

test:
	python3 -m unittest discover -s tests -v

eval:
	adk eval meeting_copilot eval/meeting_copilot.evalset.json --config_file_path=eval/test_config.json --print_detailed_results

eval-python:
	python3 -m eval.run_eval

web:
	adk web . --trace_to_cloud

deploy-cloud-run:
	gcloud run deploy meeting-copilot-adk \
		--source . \
		--region $${GOOGLE_CLOUD_LOCATION:-us-central1} \
		--set-secrets="SESSION_DB_URL=meeting-copilot-adk-session-db-url:latest,GOOGLE_API_KEY=meeting-copilot-adk-gemini-api-key:latest" \
		--set-env-vars="SESSION_BACKEND=database,ENABLE_CLOUD_TRACE=true,ENABLE_CLOUD_LOGGING=true,ENABLE_CLOUD_DLP=true"

deploy-agent-engine:
	adk deploy agent_engine \
		--project=$${GOOGLE_CLOUD_PROJECT} \
		--region=$${GOOGLE_CLOUD_LOCATION:-us-central1} \
		--display_name="Meeting Prep & Follow-Up Copilot" \
		--trace_to_cloud \
		meeting_copilot

tf-validate:
	cd terraform && terraform init -backend=false && terraform validate
