# Mobile `.zip` / `.mcaddon` → `.jar` Build Queue

Upload a **single** file here right from your phone or tablet:

1. Tap **Add file → Upload files** (on GitHub mobile) and upload **either**:
   - Your exported Java mod `.zip` from the [Bedrock2Java Converter Web App](https://rising-star2000.github.io/bedrock-to-java-converter/), **or**
   - A raw Bedrock `.mcaddon` / `.mcpack` file.
2. Tap **Commit changes** (to `main`).
3. Open **Actions → Build Mod JAR from Upload**, wait ~1–2 minutes, then download **`compiled-mod-jar`** from **Artifacts**.
   *(Unzip the downloaded artifact once to get your playable `.jar`.)*

> Note: Keep only your latest file here (or specify a filename when running **Actions → Run workflow** manually). If `build-queue/` has no uploads, manual runs test with `sample_adventure.mcaddon`.
