# Installation and upgrades

## Recommended read-only login

Create an email address just for this integration. In MySnoPUD, open
**User Profile → Connect User** and [add it as a secondary user](https://www.snopud.com/account/my-account/mysnopud-info/mysnopud-granting-secondary-access/)
for the accounts you want to import. Enable only **Usage Data** and
**Financial Information**. Leave **Make Payments** and **Edit Account Information**
off. Choose an access duration and finish setup using the email from SnoPUD.
Use that secondary login in Home Assistant. Existing users can switch with
**Reconfigure** on the same entry.

MySnoPUD controls permissions. The integration cannot restrict a primary login
or renew an expired access grant. Check the grant if account access changes.

## Install with HACS

1. In HACS, open the menu and select **Custom repositories**.
2. Add `https://github.com/matwerber1/home-assistant-snopud` as an
   **Integration**. Select SnoPUD and download the latest release.
3. Restart Home Assistant and continue at step 3 under manual installation.

For updates, back up the configuration and archive, download the update
in HACS and restart Home Assistant. Keep the existing entry. Check sync
status and compare a complete day in Energy with your portal readings.

## Manual installation

Download the versioned ZIP and SHA256SUMS from the
[latest release](https://github.com/matwerber1/home-assistant-snopud/releases/latest).
Verify with `shasum -a 256 -c SHA256SUMS` in the download folder and extract
the ZIP locally.

For updates, back up your configuration and SnoPUD archive, then replace only
`custom_components/snopud` with the extracted folder and restart Home Assistant.
Keep your existing entry and database. Check **Sync status** and the Energy
dashboard after startup. To roll back, restore the matching backup.

1. Back up Home Assistant. Test this release in a separate
   instance before upgrading an existing installation.
2. Copy the entire [snopud directory](../custom_components/snopud) into your
   configuration directory so the manifest is at
   `/config/custom_components/snopud/manifest.json`. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → SnoPUD**.
   Sign in and choose a masked account. A single available choice is preselected.
   Pick a distinct name such as Home and the first Pacific date to import.
   The default includes 30 days. The display name is visible in Home Assistant.
4. Check **Sync status** and **Last interval end** on the SnoPUD device.
   Current means the download succeeded. The utility may still be posting data.
5. Repeat setup for each additional account. Allow at least 60 seconds between
   login attempts. Each entry has its own credentials, session and archive.
   Requests are paced across all entries, so a rate limit can delay other accounts.

## Energy and upgrades

- **Add this account to Energy** defaults to off. Only enable it for independent
  imports. To remove a source, disable the option and remove it in Energy.
- Keep existing entries and back up before upgrading. A single legacy entry for
  an account follows new meters automatically. Existing statistics, entity IDs
  and the archive stay attached to the original entry. Existing history seeds
  the per-meter archive. Use reimport to collect older available meters beyond
  the correction window.
- Multiple legacy entries on one account retain separate meter filters. Their
  histories are never merged automatically. Duplicate account setup is blocked.
  Avoid rolling back an aggregated archive into a single-meter importer.
- The local database stores a hash and masked suffix per meter plus normalized
  interval data. Protect the database and its backups as private data.

**Upgrade caution** — Version 0.4.0 can store null prices. Back up before
upgrading. Older versions expect numeric prices and may fail on the new rows.
Test any rollback with a matching pre-upgrade archive in an isolated instance.

[Documentation index](overview.md)
