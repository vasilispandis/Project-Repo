# Online deployment

The repository includes a Render Blueprint in `render.yaml` and a small Docker image for the app. To create the free hosted instance:

1. Push the repository to GitHub and make sure the branch you want to publish is on GitHub.
2. Sign in to Render and choose **New → Blueprint**.
3. Connect `vasilispandis/Project-Repo` and select the branch containing `render.yaml`.
4. Review the `communedesk` web service and deploy it. Render assigns the public URL after the first build.

The hosted build is an online request-guidance preview. Ollama runs on the developer's computer and is not included in the Docker image, so online text responses use the handbook and deterministic fallback. Invoice image extraction and the Ollama-dependent showcase checks remain available in the local app. To serve model-backed responses online, a separately hosted and secured Ollama-compatible endpoint is required; do not expose a developer computer's Ollama port to the public internet.

The free web service can sleep after inactivity and has an ephemeral filesystem. Its case database can be cleared on restart or redeploy. The hosted app therefore warns visitors to use example details and explains that anyone with a case ID can view that case. Do not enter real resident or financial data.
