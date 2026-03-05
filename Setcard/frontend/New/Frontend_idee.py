import React, { useState, useEffect } from 'react';
import { Upload, FileText, FileType, Check, Loader2, Download, AlertCircle, RefreshCw, File } from 'lucide-react';

/**
 * Komponente für die Datei-Upload-Karten
 */
const FileUploadCard = ({ title, description, accept, icon: Icon, file, onFileSelect, colorClass }) => {
  const handleDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      onFileSelect(e.dataTransfer.files[0]);
    }
  };

  const handleChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      onFileSelect(e.target.files[0]);
    }
  };

  return (
    <div 
      className={`relative group border-2 border-dashed rounded-xl p-6 transition-all duration-300 flex flex-col items-center justify-center text-center cursor-pointer h-64 bg-white
        ${file ? 'border-green-500 bg-green-50' : 'border-slate-200 hover:border-blue-400 hover:bg-slate-50 hover:shadow-lg'}
      `}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
    >
      <input 
        type="file" 
        accept={accept} 
        onChange={handleChange} 
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10" 
      />
      
      <div className={`w-16 h-16 rounded-full flex items-center justify-center mb-4 transition-colors duration-300 ${file ? 'bg-green-100' : colorClass}`}>
        {file ? (
          <Check className="w-8 h-8 text-green-600" />
        ) : (
          <Icon className="w-8 h-8 text-white" />
        )}
      </div>

      <h3 className="font-bold text-slate-800 text-lg mb-2">{title}</h3>
      
      {file ? (
        <div className="flex items-center gap-2 bg-white px-3 py-1 rounded-full border border-green-200 shadow-sm animate-in fade-in slide-in-from-bottom-2">
          <FileText className="w-4 h-4 text-green-600" />
          <span className="text-sm font-medium text-green-700 truncate max-w-[180px]">{file.name}</span>
        </div>
      ) : (
        <>
          <p className="text-sm text-slate-500 mb-4 px-4">{description}</p>
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wide">Drag & Drop oder Klicken</span>
        </>
      )}
    </div>
  );
};

/**
 * Komponente für die Fortschrittsanzeige während der Verarbeitung
 */
const ProcessingStep = ({ label, status }) => {
  let icon = <div className="w-2 h-2 rounded-full bg-slate-300" />;
  let textClass = "text-slate-400";
  let borderClass = "border-slate-200";

  if (status === 'active') {
    icon = <Loader2 className="w-5 h-5 text-blue-500 animate-spin" />;
    textClass = "text-blue-600 font-semibold";
    borderClass = "border-blue-500 bg-blue-50";
  } else if (status === 'completed') {
    icon = <Check className="w-5 h-5 text-green-500" />;
    textClass = "text-slate-700 font-medium";
    borderClass = "border-green-500 bg-green-50";
  }

  return (
    <div className={`flex items-center gap-4 p-4 rounded-lg border transition-all duration-500 ${borderClass}`}>
      <div className="flex-shrink-0 w-8 h-8 flex items-center justify-center">
        {icon}
      </div>
      <span className={textClass}>{label}</span>
    </div>
  );
};

/**
 * Hauptkomponente der App
 */
export default function App() {
  const [files, setFiles] = useState({
    pptx: null,
    docx: null,
    pdf: null
  });
  
  const [appState, setAppState] = useState('idle'); // idle, processing, finished, error
  const [downloadUrl, setDownloadUrl] = useState(null);
  const [generatedFileName, setGeneratedFileName] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [progress, setProgress] = useState(0);
  const [currentStep, setCurrentStep] = useState(0);

  const steps = [
    "Lade Dateien hoch...",
    "Extrahiere Projektdaten...",
    "KI-Matching & Rephrasing...",
    "Erstelle PowerPoint..."
  ];

  const handleFileSelect = (type, file) => {
    setFiles(prev => ({ ...prev, [type]: file }));
  };

  const canGenerate = files.pptx && files.docx && files.pdf;

  const handleGenerate = async () => {
    if (!canGenerate) return;

    setAppState('processing');
    setProgress(10);
    setCurrentStep(0);
    setErrorMessage("");

    const formData = new FormData();
    formData.append('pptx', files.pptx);
    formData.append('docx', files.docx);
    formData.append('pdf', files.pdf);

    try {
      // Verbindung zum lokalen Backend (port 8000)
      const response = await fetch('http://localhost:8000/generate-setcard', {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        throw new Error(`Server Fehler: ${response.statusText}`);
      }

      setProgress(100);
      setCurrentStep(steps.length - 1);

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      
      const originalName = files.docx.name.split('.')[0];
      setGeneratedFileName(`Optimized_Setcard_${originalName}.pptx`);
      setDownloadUrl(url);
      
      setTimeout(() => {
        setAppState('finished');
      }, 500);

    } catch (error) {
      console.error("Generierung fehlgeschlagen:", error);
      setErrorMessage(error.message || "Verbindung zum Backend fehlgeschlagen. Läuft der Server?");
      setAppState('error');
    }
  };

  const resetApp = () => {
    setFiles({ pptx: null, docx: null, pdf: null });
    setAppState('idle');
    setProgress(0);
    setCurrentStep(0);
    setDownloadUrl(null);
    setErrorMessage("");
  };

  // Visuelle Fortschrittssimulation
  useEffect(() => {
    if (appState === 'processing' && progress < 90) {
      const interval = setInterval(() => {
        setProgress(old => {
          if (old >= 90) return 90;
          return old + 5; 
        });
      }, 800);
      
      return () => clearInterval(interval);
    }
  }, [appState, progress]);

  // Schritte simulieren
  useEffect(() => {
    if (appState === 'processing' && currentStep < steps.length - 1) {
      const stepInterval = setInterval(() => {
        setCurrentStep(prev => {
          if (prev >= steps.length - 2) return prev;
          return prev + 1;
        });
      }, 2000);
      return () => clearInterval(stepInterval);
    }
  }, [appState, currentStep]);

  return (
    <div className="min-h-screen bg-slate-50 font-sans text-slate-900 flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-50">
        <div className="max-w-6xl mx-auto px-6 h-20 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-blue-600 rounded-lg flex items-center justify-center shadow-lg shadow-blue-200">
              <RefreshCw className="text-white w-6 h-6" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 leading-tight">Setcard Generator</h1>
              <p className="text-xs text-slate-500 font-medium">Auto-Rephrasing Engine</p>
            </div>
          </div>
          <div className="flex items-center gap-4">
             <div className="hidden md:flex items-center px-3 py-1 bg-slate-100 rounded-full border border-slate-200">
                <div className={`w-2 h-2 rounded-full mr-2 ${appState === 'error' ? 'bg-red-500' : 'bg-green-500 animate-pulse'}`}></div>
                <span className="text-xs font-semibold text-slate-600">
                  {appState === 'error' ? 'Backend Error' : 'System Ready'}
                </span>
             </div>
          </div>
        </div>
      </header>

      <main className="flex-grow p-6 md:p-12">
        <div className="max-w-6xl mx-auto">
          
          <div className="bg-white rounded-2xl shadow-xl border border-slate-100 overflow-hidden min-h-[600px] flex flex-col relative">
            
            {/* Balken oben */}
            {appState === 'processing' && (
              <div className="absolute top-0 left-0 w-full h-1 bg-slate-100 z-10">
                <div 
                  className="h-full bg-blue-600 transition-all duration-300 ease-out"
                  style={{ width: `${progress}%` }}
                />
              </div>
            )}

            {/* Fehleransicht */}
            {appState === 'error' && (
              <div className="flex flex-col items-center justify-center h-full p-12 text-center animate-in fade-in duration-300">
                <div className="w-20 h-20 bg-red-100 rounded-full flex items-center justify-center mb-6">
                  <AlertCircle className="w-10 h-10 text-red-600" />
                </div>
                <h3 className="text-2xl font-bold text-slate-800 mb-2">Ups, das hat nicht geklappt.</h3>
                <p className="text-red-600 font-medium mb-6 bg-red-50 px-4 py-2 rounded-lg border border-red-100">
                  {errorMessage}
                </p>
                <button 
                  onClick={resetApp}
                  className="px-6 py-2 bg-slate-800 text-white rounded-lg hover:bg-slate-700 transition-colors"
                >
                  Zurück zum Start
                </button>
              </div>
            )}

            {/* Startansicht */}
            {appState === 'idle' && (
              <div className="flex flex-col h-full animate-in fade-in duration-500">
                <div className="p-10 text-center">
                  <h2 className="text-3xl font-bold text-slate-800 mb-4">Neue Projekt-Setcard erstellen</h2>
                  <p className="text-slate-500 max-w-2xl mx-auto text-lg">
                    Lade Deine Dateien hoch, um eine angepasste Setcard zu generieren. 
                    Die Anpassungen werden durch KI übernommen und können Fehler enthalten, daher überprüfe den Output immer!
                  </p>
                </div>

                <div className="px-10 pb-10 flex-grow">
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-12">
                    <FileUploadCard 
                      title="1. vorhandene Setcard" 
                      description="Die leere Setcard-Vorlage (.pptx)"
                      accept=".pptx,.ppt"
                      icon={FileType}
                      colorClass="bg-orange-500"
                      file={files.pptx}
                      onFileSelect={(f) => handleFileSelect('pptx', f)}
                    />
                    <FileUploadCard 
                      title="2. Langprofil" 
                      description="Das vollständige Langprofil aus dem profiler (.docx)"
                      accept=".docx,.doc"
                      icon={FileText}
                      colorClass="bg-blue-600"
                      file={files.docx}
                      onFileSelect={(f) => handleFileSelect('docx', f)}
                    />
                    <FileUploadCard 
                      title="3. Ausschreibung" 
                      description="Die Kundenanforderung oder das Ticket (.pdf)"
                      accept=".pdf"
                      icon={AlertCircle}
                      colorClass="bg-red-500"
                      file={files.pdf}
                      onFileSelect={(f) => handleFileSelect('pdf', f)}
                    />
                  </div>

                  <div className="flex justify-center">
                    <button
                      onClick={handleGenerate}
                      disabled={!canGenerate}
                      className={`
                        group relative px-8 py-4 rounded-xl font-bold text-lg shadow-xl transition-all duration-300 flex items-center gap-3
                        ${canGenerate 
                          ? 'bg-blue-600 hover:bg-blue-700 text-white hover:scale-105 hover:shadow-blue-200' 
                          : 'bg-slate-200 text-slate-400 cursor-not-allowed'}
                      `}
                    >
                      <RefreshCw className={`w-5 h-5 ${canGenerate ? 'group-hover:rotate-180 transition-transform duration-500' : ''}`} />
                      Setcard Generieren
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* Verarbeitungsansicht */}
            {appState === 'processing' && (
              <div className="flex flex-col items-center justify-center h-full p-12 animate-in zoom-in-95 duration-500">
                <div className="w-full max-w-md space-y-4">
                  <div className="text-center mb-8">
                    <div className="w-20 h-20 bg-blue-50 rounded-full flex items-center justify-center mx-auto mb-6">
                      <Loader2 className="w-10 h-10 text-blue-600 animate-spin" />
                    </div>
                    <h3 className="text-2xl font-bold text-slate-800">KI arbeitet...</h3>
                    <p className="text-slate-500">Ihre Dateien werden an das Backend übertragen und verarbeitet.</p>
                  </div>

                  <div className="space-y-3">
                    {steps.map((stepLabel, index) => {
                      let status = 'waiting';
                      if (index < currentStep) status = 'completed';
                      if (index === currentStep) status = 'active';
                      
                      return (
                        <ProcessingStep 
                          key={index}
                          label={stepLabel}
                          status={status}
                        />
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {/* Erfolgsansicht */}
            {appState === 'finished' && (
              <div className="flex flex-col items-center justify-center h-full p-12 text-center animate-in scale-in-95 duration-500 bg-gradient-to-b from-white to-green-50/30">
                <div className="w-24 h-24 bg-green-100 rounded-full flex items-center justify-center mb-6 shadow-green-200 shadow-xl">
                  <Check className="w-12 h-12 text-green-600" />
                </div>
                
                <h2 className="text-3xl font-bold text-slate-800 mb-2">Fertig!</h2>
                <p className="text-lg text-slate-600 max-w-lg mb-8">
                  Die Setcard wurde erfolgreich generiert.
                </p>

                <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm w-full max-w-md mb-8 flex items-center gap-4">
                  <div className="w-12 h-12 bg-orange-100 rounded-lg flex items-center justify-center text-orange-600">
                    <FileType className="w-6 h-6" />
                  </div>
                  <div className="text-left flex-grow">
                    <p className="font-bold text-slate-800 truncate">{generatedFileName || "Optimized_Setcard.pptx"}</p>
                    <p className="text-sm text-slate-500">Bereit zum Download</p>
                  </div>
                </div>

                <div className="flex gap-4">
                  <button 
                    onClick={resetApp}
                    className="px-6 py-3 rounded-lg border border-slate-300 text-slate-600 font-medium hover:bg-slate-50 hover:text-slate-900 transition-colors"
                  >
                    Neues Projekt
                  </button>
                  
                  {downloadUrl && (
                    <a 
                      href={downloadUrl} 
                      download={generatedFileName || "Optimized_Setcard.pptx"}
                      className="px-8 py-3 rounded-lg bg-green-600 text-white font-bold shadow-lg shadow-green-200 hover:bg-green-700 hover:scale-105 transition-all flex items-center gap-2 decoration-none"
                    >
                      <Download className="w-5 h-5" />
                      Datei Herunterladen
                    </a>
                  )}
                </div>
              </div>
            )}

          </div>
        </div>
      </main>
    </div>
  );
}