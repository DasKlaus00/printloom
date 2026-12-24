/* Hat das Update nach dem Neustart gegriffen?
   Die Version allein reicht nicht: Ein Neubau derselben Version (Beta) oder der Wechsel
   auf denselben Stand des anderen Kanals ändert nur das Image. */
export function updateFailed(before, info, after) {
  if (!after) return false
  const state = after.update_result?.state
  if (state === 'failed') return true
  if (state === 'ok') return false
  if (!before || after.current !== before || !info?.update_available) return false
  const alt = info.installed_digest
  const neu = after.installed_digest
  return !(alt && neu && alt !== neu)
}
