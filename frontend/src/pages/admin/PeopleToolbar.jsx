import { Download, FileUp } from "lucide-react";
import { useState } from "react";
import { apiDownload } from "../../api/client";
import { Button } from "../../components/ui";
import CsvImportModal from "../../components/CsvImportModal";
import { useToast } from "../../context/ToastContext";
import { useAction } from "../../hooks/useApi";
import { errorMessage } from "../../utils/format";

/** Import-CSV and Export-Excel buttons shared by the students, lecturers and enrolments pages. */
export default function PeopleToolbar({ label, endpoint, columns, example, selects, params, reload, fileName }) {
  const toast = useToast();
  const [importing, setImporting] = useState(false);
  const [exportFile, exporting] = useAction(async () => {
    const { page, ordering, ...filters } = params;
    toast.success(`Downloaded ${await apiDownload(`${endpoint}export/`, filters, fileName)}`);
  }, { onError: (e) => toast.error(errorMessage(e)) });
  return (
    <>
      <Button variant="secondary" icon={FileUp} onClick={() => setImporting(true)}>Import CSV</Button>
      <Button variant="secondary" icon={Download} loading={exporting} onClick={() => exportFile()}>Export Excel</Button>
      {importing && <CsvImportModal title={`Import ${label} from CSV`} endpoint={`${endpoint}import/`} columns={columns} example={example} selects={selects} onClose={() => setImporting(false)} onDone={() => { reload(); }} />}
    </>
  );
}
