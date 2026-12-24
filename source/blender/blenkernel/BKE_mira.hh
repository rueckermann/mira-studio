/* SPDX-FileCopyrightText: 2026 Mira Studio contributors
 *
 * SPDX-License-Identifier: GPL-3.0-or-later */

/** \file
 * \ingroup bke
 *
 * Mira Studio's own name and version. Mira Studio is based on Blender;
 * Blender's version (BKE_blender_version.h) stays as it is, so files stay compatible.
 */

#pragma once

#define MIRA_STUDIO_NAME "Mira Studio"
#define MIRA_STUDIO_VERSION "0.2.0"

#ifdef __cplusplus
#  include <string>
#  include "BKE_blender_version.h"

/** "Mira Studio 0.2.0 · Blender 5.3.1", for the splash screen. */
inline std::string mira_studio_version_label()
{
  return std::string(MIRA_STUDIO_NAME " " MIRA_STUDIO_VERSION "  \xC2\xB7  Blender ") +
         ::blender::BKE_blender_version_string();
}
#endif
