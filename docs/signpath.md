# Free Windows code signing with SignPath

SignPath Foundation signs eligible open-source projects for free. You do not get
your own certificate: SignPath signs with its certificate on your behalf, and it
handles renewal. Signatures are timestamped, so they stay valid after a
certificate expires. The exact programme terms can change, so check
signpath.io / signpath.org when you apply.

## 1. Apply

1. Open the SignPath Foundation / OSS programme page and apply.
2. Give: the repository URL (`https://github.com/oehrasa/MeikaDocs`), the
   license (MIT), a one-paragraph project description, the maintainer
   email, and why you need signing (Windows SmartScreen warnings).
3. Approval usually takes days to weeks. They may ask for an attribution line
   in the README.

## 2. Configure (after approval)

1. Create an **organization** and a **project** on signpath.io. This is a
   SignPath organization, not a GitHub one: a free personal organization is
   enough for an individual maintainer, with this single project inside it.
2. Install the **SignPath GitHub App** on `oehrasa/MeikaDocs` (the app can be
   installed on a personal GitHub account; no GitHub organization is needed).
3. Create an **artifact configuration** that matches the file to sign
   (`MeikaDocs.exe`, and later `MeikaDocs-Setup-*.exe`).
4. Create a **signing policy** (e.g. `release-signing`). OSS projects often need
   a manual approval for each signing request.
5. Create an **API token** (user or organization level).

Collect these values:

| Value | Where |
|---|---|
| `SIGNPATH_API_TOKEN` | API token page |
| `SIGNPATH_ORGANIZATION_ID` | organization settings (UUID) |
| `SIGNPATH_PROJECT_SLUG` | project settings |
| `SIGNPATH_POLICY_SLUG` | signing policy |
| `SIGNPATH_ARTIFACT_CONFIG` | artifact configuration slug |

Add them as GitHub repository secrets (`gh secret set NAME --repo oehrasa/MeikaDocs`).

## 3. Workflow

Once the values exist, add this job to `.github/workflows/packaging.yml`
(after the Windows bundle job). It is intentionally guarded so it never runs
without the secrets.

```yaml
  sign-windows:
    needs: bundle
    if: vars.SIGNPATH_ENABLED == 'true'      # a repository variable, so nothing runs before setup
    runs-on: ubuntu-latest
    steps:
      - uses: actions/download-artifact@v4
        with:
          name: MeikaDocs-windows-x64
      - uses: actions/upload-artifact@v4
        id: upload
        with:
          name: unsigned-windows-bundle
          path: MeikaDocs-windows-x64.zip
      - name: Submit signing request
        id: sign
        uses: signpath/github-action-submit-signing-request@v1
        with:
          api-token: ${{ secrets.SIGNPATH_API_TOKEN }}
          organization-id: ${{ secrets.SIGNPATH_ORGANIZATION_ID }}
          project-slug: ${{ secrets.SIGNPATH_PROJECT_SLUG }}
          signing-policy-slug: ${{ secrets.SIGNPATH_POLICY_SLUG }}
          artifact-configuration-slug: ${{ secrets.SIGNPATH_ARTIFACT_CONFIG }}
          github-artifact-id: ${{ steps.upload.outputs.artifact-id }}
          wait-for-completion: true
          output-artifact-directory: signed/
      - uses: actions/upload-artifact@v4
        with:
          name: MeikaDocs-windows-x64-signed
          path: signed/
```

The exact action inputs are documented by SignPath; adjust them to the version
you use. The signed executable then replaces the unsigned one in the release.

## 4. Verify

```powershell
signtool verify /pa MeikaDocs.exe
```

Until signing is active, the Windows bundle still works: SmartScreen shows a
warning that users dismiss with **More info → Run anyway**.
