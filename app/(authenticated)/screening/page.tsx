'use client';

import { useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  AlertCircle,
  CheckCircle2,
  FileImage,
  Loader2,
  Play,
  RefreshCw,
  Trash2,
  Upload,
} from 'lucide-react';
import { apiClient, ApiError } from '@/lib/api-client';
import { useAuth } from '@/lib/auth-context';
import { EyeSide, GenderType } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Alert, AlertDescription } from '@/components/ui/alert';

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB (matches backend MAX_UPLOAD_SIZE_BYTES)
const ALLOWED_MIME_TYPES = new Set([
  'image/png',
  'image/jpeg',
  'image/jpg',
  'image/tiff',
  'image/webp',
]);
const ALLOWED_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.tif', '.tiff', '.webp'];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function isAcceptedImageFile(file: File): boolean {
  const lowerName = file.name.toLowerCase();
  const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  const hasValidMime = !file.type || ALLOWED_MIME_TYPES.has(file.type.toLowerCase());
  return hasValidExt && hasValidMime;
}

export default function ScreeningPage() {
  const router = useRouter();
  const { user } = useAuth();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [formData, setFormData] = useState<{
    patient_name: string;
    patient_identifier: string;
    age: string;
    gender: GenderType;
    eye_side: EyeSide;
  }>({
    patient_name: '',
    patient_identifier: '',
    age: '',
    gender: 'M',
    eye_side: 'Unknown',
  });

  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string>('');
  const [isDragging, setIsDragging] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [error, setError] = useState('');

  const isReadOnlyRole = user?.role === 'researcher';

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    const { name, value } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  const applySelectedFile = (selectedFile: File | undefined) => {
    if (!selectedFile) return;

    if (!isAcceptedImageFile(selectedFile)) {
      setError('Unsupported file format. Please select a PNG, JPG, TIFF, or WEBP retinal image.');
      return;
    }

    if (selectedFile.size === 0) {
      setError('The selected file is empty. Please choose a valid image.');
      return;
    }

    if (selectedFile.size > MAX_FILE_SIZE_BYTES) {
      setError('File size exceeds the 10 MB maximum limit.');
      return;
    }

    setFile(selectedFile);
    setError('');

    const reader = new FileReader();
    reader.onloadend = () => {
      if (typeof reader.result === 'string') {
        setPreviewUrl(reader.result);
      }
    };
    reader.readAsDataURL(selectedFile);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    applySelectedFile(e.target.files?.[0]);
  };

  const handleClearFile = () => {
    setFile(null);
    setPreviewUrl('');
    setError('');
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (!submitting && !isReadOnlyRole) {
      setIsDragging(true);
    }
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    if (submitting || isReadOnlyRole) return;
    applySelectedFile(e.dataTransfer.files?.[0]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || isReadOnlyRole) return;

    setError('');
    setStatusMessage('');

    const parsedAge = Number(formData.age);
    if (!formData.patient_name.trim() || !formData.age || !file) {
      setError('Please complete all required patient fields and select a retinal fundus image.');
      return;
    }
    if (!Number.isInteger(parsedAge) || parsedAge < 0 || parsedAge > 120) {
      setError('Patient age must be a whole number between 0 and 120.');
      return;
    }

    setSubmitting(true);
    try {
      setStatusMessage('Uploading image to private storage...');
      const payload = new FormData();
      payload.append('file', file);
      payload.append('patient_name', formData.patient_name.trim());
      payload.append('age', String(parsedAge));
      payload.append('gender', formData.gender);
      payload.append('eye_side', formData.eye_side);
      if (formData.patient_identifier.trim()) {
        payload.append('patient_identifier', formData.patient_identifier.trim());
      }

      const createdCase = await apiClient.uploadScreening(payload);

      setStatusMessage('Running EfficientNet-B0 screening and Grad-CAM...');
      try {
        await apiClient.runPrediction(createdCase.id);
      } catch {
        // Case was persisted; navigate to case details so user can inspect or retry inference
      }

      router.push(`/cases/${createdCase.id}`);
    } catch (err) {
      setStatusMessage('');
      setError(
        err instanceof ApiError
          ? err.message
          : 'Screening submission failed. Please verify the image and try again.'
      );
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Page Heading */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-[#172B4D]">New Screening</h2>
          <p className="mt-1 text-sm text-[#64748B]">
            Upload a retinal fundus image to perform AI-assisted diabetic retinopathy screening.
          </p>
        </div>
        <span className="inline-flex w-fit items-center rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs font-medium text-[#64748B]">
          Research Use Only · EfficientNet-B0 Ordinal Regression
        </span>
      </div>

      {isReadOnlyRole && (
        <Alert className="border-amber-200 bg-amber-50 text-amber-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>
            Researcher accounts have read-only access. Sign in with a clinician or administrator
            account to create screenings.
          </AlertDescription>
        </Alert>
      )}

      {error && (
        <Alert variant="destructive" className="border-red-200 bg-red-50 text-red-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <form onSubmit={handleSubmit} className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Column: Patient Metadata & Guidelines */}
        <div className="space-y-6 lg:col-span-5">
          <Card className="border-[#E2E8F0] bg-white shadow-none">
            <CardHeader className="pb-4">
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Patient & Study Information
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Metadata stored with the private screening case
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <label htmlFor="patient_name" className="text-xs font-medium text-[#172B4D]">
                  Patient Name *
                </label>
                <Input
                  id="patient_name"
                  name="patient_name"
                  placeholder="Enter patient or subject name"
                  value={formData.patient_name}
                  onChange={handleInputChange}
                  disabled={submitting || isReadOnlyRole}
                  className="border-[#E2E8F0] bg-[#F8FAFC] text-sm text-[#172B4D] placeholder:text-[#64748B]"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="patient_identifier" className="text-xs font-medium text-[#172B4D]">
                  Patient / Study ID (Optional)
                </label>
                <Input
                  id="patient_identifier"
                  name="patient_identifier"
                  placeholder="e.g., IDRiD-003 or PAT-1042"
                  value={formData.patient_identifier}
                  onChange={handleInputChange}
                  disabled={submitting || isReadOnlyRole}
                  className="border-[#E2E8F0] bg-[#F8FAFC] text-sm text-[#172B4D] placeholder:text-[#64748B]"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <label htmlFor="age" className="text-xs font-medium text-[#172B4D]">
                    Age *
                  </label>
                  <Input
                    id="age"
                    name="age"
                    type="number"
                    min={0}
                    max={120}
                    placeholder="0–120"
                    value={formData.age}
                    onChange={handleInputChange}
                    disabled={submitting || isReadOnlyRole}
                    className="border-[#E2E8F0] bg-[#F8FAFC] text-sm text-[#172B4D]"
                  />
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="gender" className="text-xs font-medium text-[#172B4D]">
                    Gender
                  </label>
                  <select
                    id="gender"
                    name="gender"
                    value={formData.gender}
                    onChange={handleInputChange}
                    disabled={submitting || isReadOnlyRole}
                    className="h-9 w-full rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-sm text-[#172B4D] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
                  >
                    <option value="M">Male</option>
                    <option value="F">Female</option>
                    <option value="O">Other</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="eye_side" className="text-xs font-medium text-[#172B4D]">
                    Eye Side
                  </label>
                  <select
                    id="eye_side"
                    name="eye_side"
                    value={formData.eye_side}
                    onChange={handleInputChange}
                    disabled={submitting || isReadOnlyRole}
                    className="h-9 w-full rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-sm text-[#172B4D] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
                  >
                    <option value="Unknown">Unknown</option>
                    <option value="OD">Right (OD)</option>
                    <option value="OS">Left (OS)</option>
                  </select>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="border-[#E2E8F0] bg-white shadow-none">
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-semibold text-[#172B4D]">
                Acquisition Guidelines
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs text-[#64748B]">
              <div className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2563EB]" />
                <span>Use clear, centered fundus photography showing optic disc and macula.</span>
              </div>
              <div className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2563EB]" />
                <span>Accepted formats: PNG, JPG/JPEG, TIFF, or WEBP (maximum 10 MB).</span>
              </div>
              <div className="flex items-start gap-2">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2563EB]" />
                <span>Images are stored privately and validated server-side via magic bytes.</span>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Image Upload, Preview & Run Screening */}
        <div className="space-y-6 lg:col-span-7">
          <Card className="border-[#E2E8F0] bg-white shadow-none">
            <CardHeader className="pb-4">
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Retinal Fundus Image
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Select or drop a fundus image to preview before running screening
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <input
                ref={fileInputRef}
                id="retinal_image_input"
                type="file"
                accept=".png,.jpg,.jpeg,.tif,.tiff,.webp,image/png,image/jpeg,image/tiff,image/webp"
                onChange={handleFileChange}
                disabled={submitting || isReadOnlyRole}
                className="sr-only"
              />

              {!previewUrl ? (
                <div
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  className={`flex flex-col items-center justify-center rounded-md border-2 border-dashed px-6 py-12 text-center transition-colors ${
                    isDragging
                      ? 'border-[#2563EB] bg-[#EFF6FF]'
                      : 'border-[#E2E8F0] bg-[#F8FAFC]'
                  }`}
                >
                  <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-md border border-[#E2E8F0] bg-white text-[#2563EB]">
                    <Upload className="h-5 w-5" />
                  </div>
                  <p className="text-sm font-medium text-[#172B4D]">
                    Drag and drop a retinal fundus image here
                  </p>
                  <p className="mt-1 text-xs text-[#64748B]">
                    PNG, JPG, TIFF, or WEBP up to 10 MB
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={submitting || isReadOnlyRole}
                    className="mt-4 border-[#E2E8F0] bg-white text-[#172B4D] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                  >
                    Browse Files
                  </Button>
                </div>
              ) : (
                <div className="space-y-4">
                  {/* Aspect-Ratio Preserving Preview Container */}
                  <div className="flex items-center justify-center overflow-hidden rounded-md border border-[#E2E8F0] bg-slate-950 p-3">
                    <img
                      src={previewUrl}
                      alt="Selected retinal fundus preview"
                      className="max-h-80 w-auto max-w-full object-contain"
                    />
                  </div>

                  {/* File Metadata & Replace/Remove Controls */}
                  <div className="flex flex-col gap-3 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <FileImage className="h-4 w-4 shrink-0 text-[#2563EB]" />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-[#172B4D]">
                          {file?.name}
                        </p>
                        <p className="text-xs text-[#64748B]">
                          {file ? formatFileSize(file.size) : ''}
                          {file?.type ? ` · ${file.type}` : ''}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => fileInputRef.current?.click()}
                        disabled={submitting || isReadOnlyRole}
                        className="gap-1.5 border-[#E2E8F0] bg-white text-xs text-[#172B4D]"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Replace
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={handleClearFile}
                        disabled={submitting || isReadOnlyRole}
                        className="gap-1.5 border-[#E2E8F0] bg-white text-xs text-red-700 hover:bg-red-50 hover:text-red-700"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Remove
                      </Button>
                    </div>
                  </div>
                </div>
              )}

              {/* Run Screening Action */}
              <div className="flex flex-col gap-3 pt-2 sm:flex-row sm:items-center">
                <Button
                  type="submit"
                  disabled={!file || submitting || isReadOnlyRole}
                  className="flex-1 gap-2 bg-[#2563EB] text-white hover:bg-[#1D4ED8]"
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Play className="h-4 w-4" />
                  )}
                  {submitting ? statusMessage || 'Running Screening...' : 'Run Screening'}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => router.back()}
                  disabled={submitting}
                  className="border-[#E2E8F0] bg-white text-[#172B4D]"
                >
                  Cancel
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </form>

      {/* Research Disclaimer */}
      <footer className="border-t border-[#E2E8F0] pt-4 pb-2 text-center">
        <p className="text-xs text-[#64748B]">
          Research Use Only. This system is not a clinically validated diagnostic tool. AI-generated
          outputs must not be used as a substitute for professional medical judgment.
        </p>
      </footer>
    </div>
  );
}
