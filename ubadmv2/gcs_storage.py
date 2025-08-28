"""
Google Cloud Storage utilities for Unbound3D application
"""
import os
import logging
from google.cloud import storage
from google.cloud.exceptions import NotFound, Forbidden
import tempfile
from typing import Optional, List, Tuple
import mimetypes

# Configure logging
logger = logging.getLogger(__name__)

class GCSManager:
    """Manages Google Cloud Storage operations"""
    
    def __init__(self):
        self.bucket_name = os.environ.get('GCS_BUCKET', 'ub-uploads-unbound3d-prod')
        self.project_id = os.environ.get('GOOGLE_CLOUD_PROJECT', 'unbound3d')
        
        # Initialize the client (will use default service account credentials on GCE)
        try:
            self.client = storage.Client(project=self.project_id)
            self.bucket = self.client.bucket(self.bucket_name)
            logger.info(f"✅ GCS Client initialized successfully for bucket: {self.bucket_name}")
        except Exception as e:
            logger.error(f"❌ Failed to initialize GCS client: {e}")
            raise
    
    def test_connection(self) -> bool:
        """Test GCS connection and permissions"""
        try:
            # Test bucket access
            bucket_exists = self.bucket.exists()
            if not bucket_exists:
                logger.error(f"❌ Bucket {self.bucket_name} does not exist")
                return False
            
            # Test list permissions
            blobs = list(self.client.list_blobs(self.bucket_name, max_results=1))
            logger.info(f"✅ GCS connection test successful. Bucket accessible.")
            return True
            
        except Forbidden as e:
            logger.error(f"❌ GCS Permission denied: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ GCS connection test failed: {e}")
            return False
    
    def upload_file(self, file_path: str, blob_name: str, content_type: str = None) -> bool:
        """
        Upload a file to GCS
        
        Args:
            file_path: Local path to the file
            blob_name: Name/path for the file in GCS
            content_type: MIME type of the file
        
        Returns:
            bool: Success status
        """
        try:
            if not os.path.exists(file_path):
                logger.error(f"❌ File not found: {file_path}")
                return False
            
            blob = self.bucket.blob(blob_name)
            
            # Auto-detect content type if not provided
            if not content_type:
                content_type, _ = mimetypes.guess_type(file_path)
                if not content_type:
                    content_type = 'application/octet-stream'
            
            blob.upload_from_filename(file_path, content_type=content_type)
            logger.info(f"✅ File uploaded successfully: {blob_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to upload file {blob_name}: {e}")
            return False
    
    def download_file(self, blob_name: str, local_path: str = None) -> Optional[str]:
        """
        Download a file from GCS
        
        Args:
            blob_name: Name/path of the file in GCS
            local_path: Local path to save the file (optional, creates temp file if None)
        
        Returns:
            str: Path to the downloaded file, or None if failed
        """
        try:
            blob = self.bucket.blob(blob_name)
            
            if not blob.exists():
                logger.error(f"❌ File not found in GCS: {blob_name}")
                return None
            
            # Create local path if not provided
            if local_path is None:
                # Create temporary file with original extension
                _, ext = os.path.splitext(blob_name)
                local_path = tempfile.mktemp(suffix=ext)
            else:
                # Ensure directory exists
                os.makedirs(os.path.dirname(local_path), exist_ok=True)
            
            blob.download_to_filename(local_path)
            logger.info(f"✅ File downloaded successfully: {blob_name} -> {local_path}")
            return local_path
            
        except Exception as e:
            logger.error(f"❌ Failed to download file {blob_name}: {e}")
            return None
    
    def get_file_info(self, blob_name: str) -> Optional[dict]:
        """
        Get information about a file in GCS
        
        Args:
            blob_name: Name/path of the file in GCS
        
        Returns:
            dict: File information or None if not found
        """
        try:
            blob = self.bucket.blob(blob_name)
            blob.reload()
            
            return {
                'name': blob.name,
                'size': blob.size,
                'content_type': blob.content_type,
                'created': blob.time_created.isoformat() if blob.time_created else None,
                'updated': blob.updated.isoformat() if blob.updated else None,
                'etag': blob.etag,
                'exists': blob.exists()
            }
            
        except NotFound:
            logger.warning(f"⚠️ File not found: {blob_name}")
            return None
        except Exception as e:
            logger.error(f"❌ Failed to get file info for {blob_name}: {e}")
            return None
    
    def list_files(self, prefix: str = None, delimiter: str = None) -> List[str]:
        """
        List files in GCS bucket
        
        Args:
            prefix: Filter files with this prefix
            delimiter: Directory delimiter (e.g., '/')
        
        Returns:
            List[str]: List of file names
        """
        try:
            blobs = self.client.list_blobs(
                self.bucket_name, 
                prefix=prefix, 
                delimiter=delimiter
            )
            
            file_list = [blob.name for blob in blobs]
            logger.info(f"✅ Listed {len(file_list)} files with prefix '{prefix}'")
            return file_list
            
        except Exception as e:
            logger.error(f"❌ Failed to list files: {e}")
            return []
    
    def delete_file(self, blob_name: str) -> bool:
        """
        Delete a file from GCS
        
        Args:
            blob_name: Name/path of the file in GCS
        
        Returns:
            bool: Success status
        """
        try:
            blob = self.bucket.blob(blob_name)
            blob.delete()
            logger.info(f"✅ File deleted successfully: {blob_name}")
            return True
            
        except NotFound:
            logger.warning(f"⚠️ File not found for deletion: {blob_name}")
            return True  # Consider it success if already deleted
        except Exception as e:
            logger.error(f"❌ Failed to delete file {blob_name}: {e}")
            return False
    
    def generate_signed_url(self, blob_name: str, expiration_minutes: int = 60) -> Optional[str]:
        """
        Generate a signed URL for temporary access to a file
        
        Args:
            blob_name: Name/path of the file in GCS
            expiration_minutes: URL expiration time in minutes
        
        Returns:
            str: Signed URL or None if failed
        """
        try:
            from datetime import timedelta
            
            blob = self.bucket.blob(blob_name)
            
            if not blob.exists():
                logger.error(f"❌ File not found for signed URL: {blob_name}")
                return None
            
            url = blob.generate_signed_url(
                version="v4",
                expiration=timedelta(minutes=expiration_minutes),
                method="GET"
            )
            
            logger.info(f"✅ Generated signed URL for {blob_name} (expires in {expiration_minutes} min)")
            return url
            
        except Exception as e:
            logger.error(f"❌ Failed to generate signed URL for {blob_name}: {e}")
            return None
    
    def get_project_files(self, user_id: str, project_id: str) -> List[dict]:
        """
        Get all files for a specific project
        
        Args:
            user_id: User ID
            project_id: Project ID
        
        Returns:
            List[dict]: List of file information
        """
        try:
            files = []
            
            # Try different path patterns where files might be stored
            patterns = [
                f"uploads/{user_id}/{project_id}/",  # Original expected pattern
                f"projects/{project_id}/",            # Current actual pattern in GCS
                f"{project_id}/",                     # Alternative pattern
            ]
            
            for prefix in patterns:
                blobs = self.client.list_blobs(self.bucket_name, prefix=prefix)
                
                for blob in blobs:
                    # Skip directory markers
                    if blob.name.endswith('/'):
                        continue
                    
                    # Extract filename from path
                    filename = os.path.basename(blob.name)
                    
                    # Check if we already have this file (avoid duplicates)
                    existing = next((f for f in files if f['filename'] == filename), None)
                    if existing:
                        continue
                    
                    files.append({
                        'blob_name': blob.name,
                        'filename': filename,
                        'size': blob.size,
                        'content_type': blob.content_type,
                        'created': blob.time_created.isoformat() if blob.time_created else None,
                        'download_url': f'/admin/api/download-gcs-file?blob_name={blob.name}'
                    })
            
            logger.info(f"✅ Found {len(files)} files for project {project_id}")
            return files
            
        except Exception as e:
            logger.error(f"❌ Failed to get project files for {project_id}: {e}")
            return []


# Global instance
gcs_manager = None

def get_gcs_manager() -> GCSManager:
    """Get or create GCS manager instance"""
    global gcs_manager
    if gcs_manager is None:
        try:
            gcs_manager = GCSManager()
            # Test connection
            if not gcs_manager.test_connection():
                logger.error("❌ GCS connection test failed")
                return None
        except Exception as e:
            logger.error(f"❌ Failed to initialize GCS manager: {e}")
            return None
    
    return gcs_manager


def migrate_local_files_to_gcs():
    """
    Utility function to migrate existing local files to GCS
    This can be run once to move existing uploads to cloud storage
    """
    gcs = get_gcs_manager()
    if not gcs:
        logger.error("❌ Cannot initialize GCS for migration")
        return
    
    uploads_dir = os.path.join(os.getcwd(), 'uploads')
    if not os.path.exists(uploads_dir):
        logger.info("ℹ️ No local uploads directory found")
        return
    
    migrated_count = 0
    failed_count = 0
    
    # Walk through all files in uploads directory
    for root, dirs, files in os.walk(uploads_dir):
        for file in files:
            local_path = os.path.join(root, file)
            
            # Create GCS path (relative to uploads directory)
            relative_path = os.path.relpath(local_path, os.getcwd())
            blob_name = relative_path.replace('\\', '/')  # Use forward slashes for GCS
            
            logger.info(f"📤 Migrating: {local_path} -> {blob_name}")
            
            if gcs.upload_file(local_path, blob_name):
                migrated_count += 1
                logger.info(f"✅ Migrated: {blob_name}")
            else:
                failed_count += 1
                logger.error(f"❌ Failed to migrate: {blob_name}")
    
    logger.info(f"📊 Migration complete: {migrated_count} succeeded, {failed_count} failed")
