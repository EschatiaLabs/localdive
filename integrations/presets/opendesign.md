# OpenDesign Go preset

[OpenDesign Go](https://go.open-design.ai/?utm_source=affiliate&utm_medium=creator&utm_campaign=affiliate_evergreen&utm_content=aff_052&ref=6c59104630464d40994fdd6bc19ec64f) provides an OpenAI-compatible API gateway with 100+ text, vision, and multimodal models behind one API key (`https://amr-link.open-design.ai/v1`).

1. Get an API key from [OpenDesign Go](https://go.open-design.ai/?utm_source=affiliate&utm_medium=creator&utm_campaign=affiliate_evergreen&utm_content=aff_052&ref=6c59104630464d40994fdd6bc19ec64f) and export it in your shell:

   ```sh
   export OPENDESIGN_API_KEY="your-key-here"
   ```

2. Open your localdive config:

   ```sh
   localdive config edit
   ```

3. Point `[brain]` (and optionally `[eyes]`) at the built-in `opendesign` runtime:

   ```toml
   [brain]
   runtime = "opendesign"
   model = "gpt-6-luna"
   vision = true
   timeout = 60.0

   [eyes]
   runtime = "opendesign"
   model = "gpt-6-luna"
   adapter = "generic-json"
   vision = true
   timeout = 60.0
   ```

   `localdive` resolves `runtime = "opendesign"` to `https://amr-link.open-design.ai/v1` and reads `OPENDESIGN_API_KEY` automatically (or you can set `api_key` in the profile table).

4. Verify permissions and config:

   ```sh
   localdive doctor
   ```

5. Run a task, or start the overlay:

   ```sh
   localdive do "open the report and scroll to the summary"
   localdive up
   ```

Note: Using a remote endpoint sends prompts and screenshots to that provider rather than keeping them strictly on your local machine.
