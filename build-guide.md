# Form Checking AI — Build Guide (Empty Project → Complete App)

## Architecture recap
- **MainActivity** (Compose) hosts three screens via Navigation-Compose: **List → Detail → Summary**.
- **CameraActivity** (your existing View-based code, generalized) is launched from Detail and returns a result to Summary. Keeping it a separate Activity avoids fighting Compose/Fragment interop.
- Exercises are **data**, not hardcoded constants — one `ExerciseDefinition` per exercise.

---

## Phase 0 — Create the project

1. Android Studio → **New Project** → **Empty Activity** (the **Compose** variant, not the Views one — it's labeled just "Empty Activity" in current Studio versions and generates Compose boilerplate by default).
2. Language: Kotlin. Minimum SDK: **API 24** or higher (CameraX + MediaPipe both expect this as a safe floor).
3. Let it finish syncing once before touching anything.

---

## Phase 1 — Dependencies

In `app/build.gradle.kts`, add:

```kotlin
dependencies {
    // Compose Navigation
    implementation("androidx.navigation:navigation-compose:2.8.0")

    // CameraX
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.camera:camera-view:1.3.4")

    // MediaPipe
    implementation("com.google.mediapipe:tasks-vision:0.10.14")

    // Form animation (recommended over raw video — smaller, scriptable, loops cleanly)
    implementation("com.airbnb.android:lottie-compose:6.4.0")

    // Image loading for thumbnails (skip if you're just using drawable resources)
    implementation("io.coil-kt:coil-compose:2.6.0")
}
```

Sync Gradle. If any version here is stale by the time you read this, check for the latest — these libraries update often.

---

## Phase 2 — Assets

1. `app/src/main/assets/pose_landmarker_lite.task` — same model file you're already using.
2. Exercise thumbnails: drop into `res/drawable/` (e.g. `pushup_thumb.png`, `squat_thumb.png`).
3. Form animations: if using Lottie, get `.json` animation files into `res/raw/` (e.g. `pushup_form.json`). If you don't have Lottie files yet, stub this with a static image for now and swap in animations later — don't let this block the rest of the build.

---

## Phase 3 — Data layer

Create `ExerciseDefinition.kt`:

```kotlin
data class ExerciseDefinition(
    val id: String,
    val displayName: String,
    val thumbnailRes: Int,
    val formAnimationRes: Int,        // R.raw.xxx if Lottie
    val cameraAngleDescription: String,
    val description: String,
    val joints: Map<String, Triple<Int, Int, Int>>,
    val formCriteria: Map<String, Map<String, Pair<Float, Float>>>,
    val downThreshold: Float,
    val upThreshold: Float,
    val repCountingJoint: String,     // e.g. "elbow", "knee"
)

object ExerciseRepository {
    val all: List<ExerciseDefinition> = listOf(
        ExerciseDefinition(
            id = "pushup",
            displayName = "Push-up",
            thumbnailRes = R.drawable.pushup_thumb,
            formAnimationRes = R.raw.pushup_form,
            cameraAngleDescription = "Place your phone to the side, about waist height.",
            description = "Standard push-up with full range of motion.",
            joints = mapOf(
                "left_elbow" to Triple(11, 13, 15),
                "right_elbow" to Triple(12, 14, 16),
                "left_body_line" to Triple(11, 23, 27),
                "right_body_line" to Triple(12, 24, 28),
                // ...rest of your existing JOINTS map
            ),
            formCriteria = mapOf(
                "top" to mapOf("body_line" to (170f to 180f)),
                "bottom" to mapOf("body_line" to (170f to 180f)),
            ),
            downThreshold = 100f,
            upThreshold = 160f,
            repCountingJoint = "elbow",
        ),
        // Add more ExerciseDefinition entries here as you build them out
    )

    fun byId(id: String) = all.first { it.id == id }
}
```

Create `WorkoutResult.kt` (this is what CameraActivity hands back):

```kotlin
import android.os.Parcelable
import kotlinx.parcelize.Parcelize

@Parcelize
data class RepJudgement(
    val repNumber: Int,
    val good: Boolean,
    val issues: List<String>,
) : Parcelable

@Parcelize
data class WorkoutResult(
    val exerciseId: String,
    val goodReps: Int,
    val badReps: Int,
    val judgements: List<RepJudgement>,
) : Parcelable
```

Add `id("kotlin-parcelize")` to the plugins block in `build.gradle.kts` for `@Parcelize` to work.

---

## Phase 4 — Compose navigation shell

`MainActivity.kt`:

```kotlin
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            AppNavHost()
        }
    }
}

@Composable
fun AppNavHost(navController: NavHostController = rememberNavController()) {
    NavHost(navController = navController, startDestination = "list") {
        composable("list") {
            ExerciseListScreen(
                exercises = ExerciseRepository.all,
                onExerciseClick = { id -> navController.navigate("detail/$id") }
            )
        }
        composable(
            "detail/{exerciseId}",
            arguments = listOf(navArgument("exerciseId") { type = NavType.StringType })
        ) { backStackEntry ->
            val exerciseId = backStackEntry.arguments!!.getString("exerciseId")!!
            ExerciseDetailScreen(
                exercise = ExerciseRepository.byId(exerciseId),
                onWorkoutFinished = { result ->
                    // stash result where Summary can read it — simplest approach:
                    // a small shared ViewModel, or SavedStateHandle on the nav back stack entry
                    navController.currentBackStackEntry
                        ?.savedStateHandle?.set("workoutResult", result)
                    navController.navigate("summary")
                }
            )
        }
        composable("summary") { backStackEntry ->
            val result = navController.previousBackStackEntry
                ?.savedStateHandle?.get<WorkoutResult>("workoutResult")
            SummaryScreen(
                result = result,
                onDone = { navController.popBackStack("list", inclusive = false) }
            )
        }
    }
}
```

*(`savedStateHandle` works fine for passing a `Parcelable` between destinations — no extra library needed.)*

---

## Phase 5 — List screen

```kotlin
@Composable
fun ExerciseListScreen(exercises: List<ExerciseDefinition>, onExerciseClick: (String) -> Unit) {
    LazyVerticalGrid(columns = GridCells.Fixed(2), contentPadding = PaddingValues(16.dp)) {
        items(exercises) { exercise ->
            Card(
                modifier = Modifier
                    .padding(8.dp)
                    .clickable { onExerciseClick(exercise.id) }
            ) {
                Column {
                    Image(
                        painter = painterResource(exercise.thumbnailRes),
                        contentDescription = exercise.displayName,
                        modifier = Modifier.fillMaxWidth().aspectRatio(1f),
                        contentScale = ContentScale.Crop,
                    )
                    Text(
                        exercise.displayName,
                        modifier = Modifier.padding(8.dp),
                        style = MaterialTheme.typography.titleMedium,
                    )
                }
            }
        }
    }
}
```

---

## Phase 6 — Detail screen

```kotlin
@Composable
fun ExerciseDetailScreen(exercise: ExerciseDefinition, onWorkoutFinished: (WorkoutResult) -> Unit) {
    val context = LocalContext.current
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { activityResult ->
        val result = activityResult.data?.getParcelableExtra<WorkoutResult>("workoutResult")
        if (result != null) onWorkoutFinished(result)
    }

    Column(modifier = Modifier.fillMaxSize()) {
        // Form animation
        LottieAnimation(
            composition = rememberLottieComposition(
                LottieCompositionSpec.RawRes(exercise.formAnimationRes)
            ).value,
            iterations = LottieConstants.IterateForever,
            modifier = Modifier.fillMaxWidth().height(240.dp),
        )

        Text(
            exercise.cameraAngleDescription,
            modifier = Modifier.padding(16.dp),
            style = MaterialTheme.typography.bodyMedium,
        )
        Text(
            exercise.description,
            modifier = Modifier.padding(horizontal = 16.dp),
            style = MaterialTheme.typography.bodySmall,
        )

        Spacer(modifier = Modifier.weight(1f))

        Button(
            onClick = {
                val intent = Intent(context, CameraActivity::class.java)
                intent.putExtra("exerciseId", exercise.id)
                launcher.launch(intent)
            },
            modifier = Modifier
                .fillMaxWidth()
                .padding(24.dp)
                .height(56.dp),
        ) {
            Text("Start", style = MaterialTheme.typography.titleLarge)
        }
    }
}
```

---

## Phase 7 — Generalize the camera screen

Rename your existing `MainActivity.kt` (the camera/pose one) to **`CameraActivity.kt`**. Changes needed:

1. **Read the exercise on launch:**
   ```kotlin
   private lateinit var exercise: ExerciseDefinition

   override fun onCreate(savedInstanceState: Bundle?) {
       super.onCreate(savedInstanceState)
       val exerciseId = intent.getStringExtra("exerciseId") ?: "pushup"
       exercise = ExerciseRepository.byId(exerciseId)
       // ...rest of onCreate as before
   }
   ```
2. **Replace all references** to the old top-level `JOINTS`, `FORM_CRITERIA`, `DOWN_THRESHOLD`, `UP_THRESHOLD` with `exercise.joints`, `exercise.formCriteria`, `exercise.downThreshold`, `exercise.upThreshold`. `getJointAngles()`, `evaluatePushupForm()` (rename to `evaluateForm()`), and `RepCounter`'s constructor all take these as parameters now instead of reading globals.
3. **RepCounter needs to accumulate judgements**, not just the last one:
   ```kotlin
   private val judgements = mutableListOf<RepJudgement>()
   // inside judgeRep(), after computing repIsGood and issues:
   judgements.add(RepJudgement(repCount, repIsGood, issues))
   ```
   Expose `fun getJudgements(): List<RepJudgement> = judgements`.
4. **Big reps counter + exit button** — this can stay plain XML/View, layered in `activity_main.xml` on top of the camera preview:
   ```xml
   <TextView
       android:id="@+id/repsTextView"
       android:layout_width="wrap_content"
       android:layout_height="wrap_content"
       android:textColor="#FFFFFF"
       android:textSize="64sp"
       android:textStyle="bold"
       android:shadowColor="#000000"
       android:shadowDx="2"
       android:shadowDy="2"
       android:shadowRadius="6"
       android:layout_margin="24dp" />

   <ImageButton
       android:id="@+id/exitButton"
       android:layout_width="48dp"
       android:layout_height="48dp"
       android:layout_gravity="top|end"
       android:layout_margin="24dp"
       android:src="@android:drawable/ic_menu_close_clear_cancel"
       android:background="@android:color/transparent" />
   ```
5. **On exit tap, finish with a result:**
   ```kotlin
   exitButton.setOnClickListener {
       val result = WorkoutResult(
           exerciseId = exercise.id,
           goodReps = repCounter.goodRepCount,
           badReps = repCounter.badRepCount,
           judgements = repCounter.getJudgements(),
       )
       val intent = Intent()
       intent.putExtra("workoutResult", result)
       setResult(RESULT_OK, intent)
       finish()
   }
   ```
6. Register `CameraActivity` in `AndroidManifest.xml`.

---

## Phase 8 — Summary screen

```kotlin
@Composable
fun SummaryScreen(result: WorkoutResult?, onDone: () -> Unit) {
    if (result == null) {
        Text("No workout data.")
        return
    }
    Column(modifier = Modifier.fillMaxSize().padding(24.dp)) {
        Text("Good reps: ${result.goodReps}", style = MaterialTheme.typography.headlineSmall)
        Text("Bad reps: ${result.badReps}", style = MaterialTheme.typography.headlineSmall)

        Spacer(modifier = Modifier.height(16.dp))

        LazyColumn(modifier = Modifier.weight(1f)) {
            items(result.judgements.filter { !it.good }) { rep ->
                Text("Rep ${rep.repNumber}:", style = MaterialTheme.typography.titleSmall)
                rep.issues.forEach { Text("  • $it") }
                Spacer(modifier = Modifier.height(8.dp))
            }
        }

        Button(onClick = onDone, modifier = Modifier.fillMaxWidth()) {
            Text("Done")
        }
    }
}
```

---

## Phase 9 — Wire it up and test

1. Build → Rebuild Project. Fix any import errors (usually missing dependency or wrong package name).
2. Run on a device (emulator camera feeds are unreliable for pose work — use a real phone).
3. Test flow end to end: List → tap Push-up → see animation/instructions → Start → do a few reps → exit → Summary shows correct counts and issues.
4. Add your second exercise (squat, plank, whatever's next) as a new `ExerciseDefinition` entry — this is the real test that the generalization in Phase 7 actually worked, since nothing in `CameraActivity` should need to change to support it.

---

## Known follow-ups (not blockers, but worth tracking)
- Lottie animation files for each exercise still need to be sourced/created.
- Front vs. back camera choice per exercise (some forms are easier to check from the side, which usually means back camera propped up, vs. front camera for self-facing checks).
- Persisting workout history across sessions isn't in this plan yet — right now `WorkoutResult` dies once Summary is dismissed.
