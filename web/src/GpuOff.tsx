// Shown wherever a feature needs the Modal GPUs, which are switched off to stop the daily bill.
export const CONTACT='https://github.com/Ibad-10'
export function GpuOff({children}:{children?:React.ReactNode}) {
  return <p className="notice" role="status">{children ?? 'This part needs the live GPUs, which are switched off.'}{' '}
    Want to test it live? <a href={CONTACT} target="_blank" rel="noreferrer">Contact Ibad</a></p>
}
