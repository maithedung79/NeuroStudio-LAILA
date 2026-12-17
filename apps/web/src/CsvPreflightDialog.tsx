import { Dialog } from './projects/ProjectLibrary';
import { getLanguage } from './i18n';
import { preflightText, type CsvPreflight } from './csvPreflight';
const tr = (vi:string,en:string) => getLanguage()==='en'?en:vi;
export function CsvPreflightDialog({report,error,close,confirm,repair}: {report?:CsvPreflight;error?:string;close:()=>void;confirm:()=>void;repair:(field:string)=>void}) {
  return <Dialog title={tr('Kiểm tra CSV trước khi huấn luyện','Check CSV before training')} close={close}>
    {!report&&!error&&<p role="status">{tr('Đang kiểm tra nhãn, đặc trưng và các tập dữ liệu…','Checking target, features and data splits…')}</p>}
    {error&&<p role="alert">{error}</p>}
    {report&&<>
      <p>{report.rows} {tr('dòng','rows')} · {tr('Nhãn','Target')} <strong>{report.target}</strong> · {report.features.length} {tr('đặc trưng','features')}</p>
      <p>{report.features.join(', ')}</p>
      <p>{tr('Ô nhãn trống','Missing targets')} {report.target_missing}</p>
      <ul>{Object.entries(report.class_counts).map(([name,count])=><li key={name}>{name} · {count}</li>)}</ul>
      <p>{report.explicit_splits?tr('Ba tập đã chia sẵn. Tỷ lệ được khóa theo tệp.','Three predefined splits. Ratios follow the files.'):tr('Số dòng từ cách chia theo tỷ lệ và seed hiện tại.','Row counts from the configured ratios and seed.')}</p>
      {report.split_counts&&<p>Train / Validation / Test · {['train','validation','test'].map(key=>report.split_counts![key]).join(' / ')}</p>}
      {report.errors.map((reason,i)=><div role="alert" key={i}><p>{(preflightText[reason.code]??[tr('Kiểm tra lại cấu hình dữ liệu và cách chia tập.','Review the data and split settings.'),'Review the data and split settings.'])[getLanguage()==='en'?1:0]} ({reason.code})</p><button className="secondary" onClick={()=>repair(reason.field)}>{tr('Sửa dữ liệu','Edit data')}</button></div>)}
      {report.warnings.map((reason,i)=><p key={i}>{(preflightText[reason.code]??[reason.code,reason.code])[getLanguage()==='en'?1:0]} {reason.column} {reason.count??''}</p>)}
      <button className="primary" disabled={!!report.errors.length} onClick={confirm}>{tr('Xác nhận và huấn luyện','Confirm and train')}</button>
    </>}
    <button className="secondary" onClick={close}>{tr('Quay lại','Go back')}</button>
  </Dialog>;
}
