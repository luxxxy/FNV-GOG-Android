# CircleCI build setup

This repository now has a Windows-based CircleCI pipeline. It uses the same Windows build route as the existing GitHub Actions workflow, because the upstream native-code generator is currently invoked through Windows batch scripts.

## One-time setup

1. Sign in at [CircleCI](https://circleci.com/) using the GitHub account that can access `luxxxy/FNV-GOG-Android`.
2. In CircleCI, add the private repository as a project and enable its pipeline.
3. Open the CircleCI project settings and add an environment variable:
   - Name: `GITHUB_TOKEN`
   - Value: a GitHub fine-grained personal access token.
4. Limit that token to the `luxxxy/FNV-GOG-Android` repository and grant **Contents: Read-only** access. It is used only to download the four GOG build inputs from the private `gog-build-1` release.
5. Start the pipeline from CircleCI.

The default release tag is `gog-build-1`. If the four build inputs are moved to another release tag, change `RELEASE_TAG` in the CircleCI project environment variables.

## Output

A successful run publishes `port/Fallout-debug.apk` as the CircleCI artifact named **Fallout-GOG-Android-APK**.

The pipeline also installs the DirectSound diagnostics patch and the launcher diagnostic viewer. This is a diagnostic APK, not a claim that the missing gunshot/melee sounds are fixed.

## Billing

The pipeline uses CircleCI's Windows medium VM, billed at 40 credits per minute. CircleCI's Free plan currently includes 30,000 credits/month (equivalent to 6,000 minutes only on the 5-credit/minute small Docker class). If all 30,000 credits were available for Windows medium, that would be at most 750 Windows VM minutes per month; setup and compilation time both count. Check the project's usage page before repeated builds. Sources: [CircleCI plans](https://circleci.com/pricing/) and [credit price list](https://circleci.com/pricing/price-list/).
