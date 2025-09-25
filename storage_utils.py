import os
import datetime
from google.cloud import storage
from werkzeug.utils import secure_filename
import io
# PyPDF2 and docx are imported here but primarily used for extraction functions in utils.py
# If you remove them from utils, you'd need them here if extraction was done directly.

def upload_audio_to_gcs(local_file_path: str, user_id: str, bucket_name: str, filename_override: str = None) -> str | None: # Added filename_override parameter with default None
    """
    Uploads a local file (e.g., a synthesized audio file, or an uploaded document)
    to Google Cloud Storage.
    The file will be stored under a user-specific prefix (acting like a folder) in the bucket.

    Args:
        local_file_path (str): The path to the temporary local file on the server's disk.
        user_id (str): The ID of the user (e.g., their username or unique ID from Flask-Login).
        bucket_name (str): The name of the GCS bucket where the file should be uploaded.
        filename_override (str, optional): If provided, this filename will be used for the GCS blob.
                                           Otherwise, the original filename from local_file_path will be secured.

    Returns:
        str | None: The full path of the uploaded blob in GCS
                    (e.g., "user_id/filename.mp3" or "user_id/document.pdf") on success,
                    None on failure.
    """
    try:
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)

        if filename_override: # Use override if provided
            filename = secure_filename(filename_override)
        else: # Otherwise, use the original logic
            filename = secure_filename(os.path.basename(local_file_path))

        destination_blob_name = f"{user_id}/{filename}"

        blob = bucket.blob(destination_blob_name)
        blob.upload_from_filename(local_file_path)

        print(f"✅ File {local_file_path} uploaded to gs://{bucket_name}/{destination_blob_name}.")
        return destination_blob_name
    except Exception as e:
        print(f"❌ Error uploading file {local_file_path} to GCS: {e}")
        return None

def list_user_audio_files(user_id: str, bucket_name: str) -> list | None:
    """
    Lists all files (blobs) in the specified GCS bucket that belong to a specific user.
    Files are identified by their prefix (e.g., "user_id/").
    This function now also categorizes files for filtering.

    ... [rest of the docstring] ...
    """
    try:
        storage_client = storage.Client()
        blobs = storage_client.list_blobs(bucket_name, prefix=f"{user_id}/")

        file_list = []
        for blob in blobs:
            if not blob.name.endswith('/'):
                file_name_lower = os.path.basename(blob.name).lower()
                
                # Determine file category based on filename convention
                file_category = 'hd-voice' # Default category
                if 'merged_audio' in file_name_lower:
                    file_category = 'merged'
                elif 'multispeaker' in file_name_lower:
                    file_category = 'multispeaker'
                # Note: 'hd-voice' is the fallback for any other synthesized file
                
                file_list.append({
                    "name": os.path.basename(blob.name),
                    "path": blob.name,
                    "created": blob.time_created.isoformat(),
                    "size_kb": round(blob.size / 1024, 2),
                    "content_type": blob.content_type,
                    "category": file_category # NEW: Add the category here
                })
        return file_list
    except Exception as e:
        print(f"❌ Error listing files for user {user_id}: {e}")
        return None

def generate_download_signed_url(blob_name: str, bucket_name: str) -> str | None:
    """
    Generates a secure, temporary (pre-signed) URL to download a specific file from GCS.
    This URL is valid for a limited time and allows temporary access to private GCS objects.

    Args:
        blob_name (str): The full path of the blob in GCS (e.g., "user_id/filename.mp3").
        bucket_name (str): The name of the GCS bucket where the blob is located.

    Returns:
        str | None: The pre-signed URL on success, None on failure.
    """
    try:
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)

        if not blob.exists():
            print(f"ℹ️ Blob {blob_name} does not exist. Cannot generate signed URL.")
            return None

        expiration_time = datetime.timedelta(minutes=15) # URL valid for 15 minutes

        url = blob.generate_signed_url(
            version="v4",
            expiration=expiration_time,
            method="GET",
        )
        return url
    except Exception as e:
        print(f"❌ Error generating signed URL for {blob_name}: {e}")
        return None

def delete_file_from_gcs(blob_name: str, bucket_name: str) -> bool:
    """
    Deletes a specific file (blob) from Google Cloud Storage.

    Args:
        blob_name (str): The full path of the blob in GCS to delete.
        bucket_name (str): The name of the GCS bucket.

    Returns:
        bool: True if deletion was successful or if the file didn't exist, False otherwise.
    """
    try:
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)

        if not blob.exists():
            print(f"ℹ️ File {blob_name} does not exist in bucket {bucket_name}. No action needed.")
            return True

        blob.delete()
        print(f"🗑️ File {blob_name} deleted from bucket {bucket_name}.")
        return True
    except Exception as e:
        print(f"❌ Error deleting file {blob_name}: {e}")
        return False

def download_file_to_bytes(blob_name: str, bucket_name: str) -> bytes | None:
    """
    Downloads a specific file from GCS directly into memory as bytes.
    This is useful for processing files without saving them to local disk first.

    Args:
        blob_name (str): The full path of the blob in GCS to download.
        bucket_name (str): The name of the GCS bucket.

    Returns:
        bytes | None: The file's content as bytes on success, None if the file doesn't exist or on error.
    """
    try:
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)

        if not blob.exists():
            print(f"ℹ️ File {blob_name} does not exist in bucket {bucket_name}.")
            return None

        file_content_bytes = blob.download_as_bytes()
        print(f"⬇️ File {blob_name} downloaded to memory ({len(file_content_bytes)} bytes).")
        return file_content_bytes
    except Exception as e:
        print(f"❌ Error downloading file {blob_name} to bytes: {e}")
        return None

if __name__ == '__main__':
    # REMEMBER to set your GOOGLE_APPLICATION_CREDENTIALS environment variable
    # before running this block directly.
    TEST_BUCKET = "svaraflow-audio-output"
    TEST_USER = "test_user_from_script"
    TEST_LOCAL_FILE = "test_upload_file.txt"

    with open(TEST_LOCAL_FILE, "w") as f:
        f.write("This is a test file for GCS upload.")
    print(f"Created local test file: {TEST_LOCAL_FILE}")

    # Test with filename_override
    gcs_path = upload_audio_to_gcs(TEST_LOCAL_FILE, TEST_USER, TEST_BUCKET, filename_override="my_overridden_test_file.txt")
    if gcs_path:
        print(f"Uploaded to: {gcs_path}")

        print("\n--- Listing Files ---")
        files_list = list_user_audio_files(TEST_USER, TEST_BUCKET)
        if files_list:
            for f in files_list:
                print(f"Found: {f['name']} (Path: {f['path']})")
        else:
            print("No files found or error during listing.")

        print("\n--- Generating Signed URL ---")
        signed_url = generate_download_signed_url(gcs_path, TEST_BUCKET)
        if signed_url:
            print(f"Signed URL: {signed_url}")
        else:
            print("Failed to generate signed URL.")

        print("\n--- Downloading File to Bytes ---")
        downloaded_bytes = download_file_to_bytes(gcs_path, TEST_BUCKET)
        if downloaded_bytes:
            print(f"Downloaded content (first 50 bytes): {downloaded_bytes[:50].decode('utf-8')}")
        else:
            print("Failed to download file to bytes.")

        print("\n--- Deleting File ---")
        delete_success = delete_file_from_gcs(gcs_path, TEST_BUCKET)
        if delete_success:
            print(f"File {gcs_path} deletion status: OK")
        else:
            print(f"File {gcs_path} deletion status: FAILED")

    else:
        print("Upload failed, cannot proceed with other tests.")

    if os.path.exists(TEST_LOCAL_FILE):
        os.unlink(TEST_LOCAL_FILE)
        print(f"Cleaned up local test file: {TEST_LOCAL_FILE}")