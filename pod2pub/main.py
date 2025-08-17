"""Main entry point for Pod2Pub application."""

import sys
from pathlib import Path

# Add the project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from pod2pub.ui.main_window import main
from pod2pub.utils.logger import get_logger, setup_file_logging
from pod2pub.config.settings import settings

# Setup logging
logger = get_logger(__name__)
setup_file_logging()


def run_application():
    """Run the Pod2Pub application."""
    try:
        logger.info("Starting Pod2Pub application")
        logger.info(f"Data directory: {settings.data_dir}")
        logger.info(f"Database URL: {settings.database_url}")
        
        # Run the main application
        main()
        
    except KeyboardInterrupt:
        logger.info("Application interrupted by user")
    except Exception as e:
        logger.error(f"Application failed to start: {e}")
        raise
    finally:
        logger.info("Pod2Pub application stopped")


if __name__ == "__main__":
    run_application()